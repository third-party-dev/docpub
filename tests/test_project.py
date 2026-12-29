"""Exercise the public entry points with an unrelated fixture project."""

import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from zipfile import ZipFile

import yaml
from lxml import html

from thirdparty_docpub import output

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURE = PACKAGE / "tests/fixtures/project"


class ProjectTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.source = self.directory / "source project"
        self.output = self.directory / "dist elsewhere"
        self.output.mkdir()
        (self.output / "neighbor.txt").write_text("keep this", encoding="utf-8")
        shutil.copytree(FIXTURE, self.source)

    def build(self, *options, success=True, targets="web,astro,epub"):
        result = subprocess.run(
            [sys.executable, "-m", "thirdparty_docpub", "build", "--project-root", str(self.source),
             "--manifest", "docs/manifest.yml", "--out", str(self.output), "--targets", targets, *options],
            cwd=self.directory, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_artifacts_links_and_output_ownership(self):
        self.build()
        published = self.output / "web"
        page = html.parse(published / "guide-overview-md.html")
        self.assertIn("reference.html#reference--options", page.xpath("//main//a/@href"))
        self.assertIn("api-records-reader.html#api-records-reader--member-read", page.xpath("//main//a/@href"))
        self.assertFalse(list(published.glob("*private*")))
        listing = published / "listing-file-records-py.html"
        listing_content = listing.read_bytes()
        self.assertIn(b"source-file", listing_content)
        asset = self.source / "docs/assets/flow.svg"
        self.assertEqual(hashlib.sha256(asset.read_bytes()).digest(),
                         hashlib.sha256((published / "assets/flow.svg").read_bytes()).digest())
        astro = self.output / "astro/src/content/docs/manual/_pipeline/guide-overview-md.html"
        self.assertIn('/manual/reference#reference--options', astro.read_text(encoding="utf-8"))
        with ZipFile(self.output / "book.epub") as archive:
            self.assertIn("OEBPS/epub-notes.xhtml", archive.namelist())
            self.assertEqual(archive.read("OEBPS/assets/flow.svg"), asset.read_bytes())

        (published / "unrelated.html").write_text("keep this", encoding="utf-8")
        (self.source / "docs/guide/extra.md").write_text("# Extra", encoding="utf-8")
        self.build(targets="web")
        extra = published / "guide-extra-md.html"
        self.assertTrue(extra.exists())
        (self.source / "docs/guide/extra.md").unlink()
        self.build(targets="web")
        self.assertFalse(extra.exists())
        self.assertEqual(listing.read_bytes(), listing_content)
        self.assertEqual((published / "unrelated.html").read_text(encoding="utf-8"), "keep this")
        self.assertEqual((self.output / "neighbor.txt").read_text(encoding="utf-8"), "keep this")

    def test_required_ignored_inputs_and_failed_build_preserve_artifacts(self):
        self.build(targets="web")
        original = (self.output / "web/index.html").read_bytes()
        ignore = self.source / ".publishignore"
        baseline = ignore.read_text(encoding="utf-8")
        for content in ("/docs/reference/options.html", "/docs/assets/flow.svg"):
            with self.subTest(content=content):
                ignore.write_text(baseline + content + "\n", encoding="utf-8")
                failed = self.build(success=False, targets="web,epub")
                self.assertIn("excluded by publishing rules", failed.stderr)
                self.assertIn(content.lstrip("/"), failed.stderr)
                self.assertEqual((self.output / "web/index.html").read_bytes(), original)
                self.assertFalse((self.output / "book.epub").exists())

    def test_stylesheet_and_symlink_use_project_ignore(self):
        docs = self.source / "docs"
        (docs / "guide/alias.svg").symlink_to("../assets/flow.svg")
        manifest = docs / "manifest.yml"
        manifest.write_text(manifest.read_text() + "\ntheme: theme.css\n", encoding="utf-8")
        (docs / "theme.css").write_text('@import "assets/extra.css";', encoding="utf-8")
        (docs / "assets/extra.css").write_text('section { background-image: url(../guide/alias.svg); }',
                                             encoding="utf-8")
        self.build(targets="web")
        copied = self.output / "web/assets/extra.css"
        self.assertIn('url("flow.svg")', copied.read_text(encoding="utf-8"))
        with (self.source / ".publishignore").open("a", encoding="utf-8") as ignore:
            ignore.write("/docs/assets/flow.svg\n")
        failed = self.build(success=False, targets="web")
        self.assertIn("excluded by publishing rules", failed.stderr)

    def test_custom_generator_sees_only_accepted_declared_inputs(self):
        docs = self.source / "docs"
        (docs / "inputs").mkdir()
        (docs / "inputs/keep.txt").write_text("published input", encoding="utf-8")
        (docs / "inputs/drop.txt").write_text("excluded input", encoding="utf-8")
        (docs / "generator.py").write_text(
            'import argparse\nfrom pathlib import Path\n'
            'parser = argparse.ArgumentParser()\n'
            'for flag in ("--root", "--out", "--symbols"):\n'
            '    parser.add_argument(flag, type=Path)\n'
            'args = parser.parse_args()\n'
            'files = sorted((args.root / "inputs").iterdir())\n'
            'assert [item.name for item in files] == ["keep.txt"]\n'
            'args.out.write_text("<h1>Generated</h1><p>" + files[0].read_text() + "</p>")\n'
            'args.symbols.write_text("[]")\n',
            encoding="utf-8",
        )
        manifest_path = docs / "manifest.yml"
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        manifest["parts"].append({
            "id": "generated", "type": "generated", "generator": "generator.py", "inputs": ["inputs"],
        })
        manifest_path.write_text(yaml.safe_dump(manifest), encoding="utf-8")
        with (self.source / ".publishignore").open("a", encoding="utf-8") as ignore:
            ignore.write("/docs/inputs/drop.txt\n")
        self.build(targets="web")
        page = html.parse(self.output / "web/generated.html")
        self.assertIn("published input", page.xpath("//main//p/text()"))

    @unittest.skipUnless(shutil.which("mandoc") and shutil.which("makeinfo"), "requires mandoc and makeinfo")
    def test_all_targets(self):
        from pypdf import PdfReader

        self.build(targets="web,astro,pdf,epub,man,info,llms")
        pdf = PdfReader(self.output / "book.pdf")
        self.assertTrue(pdf.outline)
        self.assertIn("reference--options", pdf.named_destinations)
        self.assertIn("read one record", " ".join(page.extract_text() for page in pdf.pages))
        self.assertIn("Use the next flag", (self.output / "man/records.7").read_text(encoding="utf-8"))
        self.assertIn(b"Use the next flag", (self.output / "info/records.info").read_bytes())
        if checker := shutil.which("epubcheck"):
            # Debian's is a jar, which only a shell or java starts.
            command = ["java", "-jar", checker] if Path(checker).resolve().suffix == ".jar" else [checker]
            result = subprocess.run([*command, str(self.output / "book.epub")], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class OutputTests(unittest.TestCase):
    def test_failed_install_restores_prior_outputs_and_can_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            out = root / "out"
            stage = root / "stage"
            stage.mkdir()
            (stage / "a").write_text("original", encoding="utf-8")
            output.publish(out, {"web": stage})
            (stage / "a").write_text("replacement", encoding="utf-8")
            (stage / "b").write_text("new file", encoding="utf-8")
            write = output.write_atomic

            def fail_second_artifact(path, contents):
                if path.name == "b":
                    raise OSError("simulated write failure")
                write(path, contents)

            with patch.object(output, "write_atomic", fail_second_artifact):
                with self.assertRaisesRegex(OSError, "simulated write failure"):
                    output.publish(out, {"web": stage})
            self.assertEqual((out / "a").read_text(encoding="utf-8"), "original")
            self.assertFalse((out / "b").exists())
            output.publish(out, {"web": stage})
            self.assertEqual((out / "a").read_text(encoding="utf-8"), "replacement")
            self.assertEqual((out / "b").read_text(encoding="utf-8"), "new file")


class WrapperTests(unittest.TestCase):
    def test_installed_program_is_called_the_same(self):
        """A project calls `docpub build ...`, and must not have to know whether that's the wrapper or the installed package."""
        self.assertRegex((PACKAGE / "pyproject.toml").read_text(), r'(?m)^docpub = "thirdparty_docpub.build:main"$')
        native = subprocess.run([sys.executable, "-m", "thirdparty_docpub", "build", "--help"], capture_output=True, text=True, check=True).stdout
        wrapper = subprocess.run(["sh", PACKAGE / "bin/docpub", "--help"], capture_output=True, text=True, check=True).stdout
        options = lambda text: set(re.findall(r"--[a-z][a-z-]+", text)) - {"--help"}
        self.assertEqual(options(native), options(wrapper) - {"--engine"})

    def test_engine_selection_and_path_translation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            commands = root / "bin"
            commands.mkdir()
            log = root / "calls"
            project = root / "project with spaces"
            project.mkdir()
            (project / "manifest.yml").write_text("title: Wrapper test\n", encoding="utf-8")
            script = """#!/bin/sh
case "$1" in
info) [ "${0##*/}" != docker ] || [ "${DOCPUB_TEST_NO_DOCKER:-}" != 1 ]; exit $? ;;
esac
printf '%s|%s\\n' "${0##*/}" "$*" >> "$DOCPUB_TEST_LOG"
case "$1" in
image) [ -f "$DOCPUB_TEST_IMAGE" ] ;;
load|build) : > "$DOCPUB_TEST_IMAGE" ;;
save) echo contents ;;
esac || exit 1
case " $* " in *' destination '*) printf '/project/outputs/docpub\\n' ;; esac
"""
            for engine in ("docker", "podman"):
                fake = commands / engine
                fake.write_text(script, encoding="utf-8")
                fake.chmod(stat.S_IRWXU)
            env = {**os.environ, "PATH": str(commands) + os.pathsep + os.environ["PATH"], "DOCPUB_TEST_LOG": str(log),
                   "DOCPUB_CACHE": str(root / "cache"), "DOCPUB_TEST_IMAGE": str(root / "image")}
            command = [str(PACKAGE / "bin/docpub"), "build", "--project-root", str(project), "--targets", "web"]
            for options, no_docker, chosen in (([], False, "docker"), ([], True, "podman"),
                                                (["--engine", "podman"], False, "podman")):
                log.write_text("", encoding="utf-8")
                result = subprocess.run(command + options, capture_output=True, text=True,
                                        env={**env, "DOCPUB_TEST_NO_DOCKER": str(int(no_docker))}, cwd=root)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                calls = log.read_text(encoding="utf-8").splitlines()
                calls = [line for line in calls if "|run " in line]
                self.assertEqual(len(calls), 2)
                self.assertTrue(all(line.startswith(chosen + "|") for line in calls))
                self.assertIn(f"{project}:/project:ro", calls[-1])
                self.assertRegex(calls[-1], "localhost/docpub:[0-9a-f]{16} build")
                self.assertIn(":/project/outputs/docpub:rw", calls[-1])
                # Never with an empty value, at which the PDF and the EPUB stop.
                self.assertIn("-e SOURCE_DATE_EPOCH ", calls[-1])
            # The image was built once and is an archive now, which another engine loads: nothing is built, or downloaded, again.
            archive, = (root / "cache/images").iterdir()
            self.assertRegex(archive.name, r"^docpub-[0-9a-f]{16}\.tar\.gz$")
            (root / "image").unlink()
            log.write_text("", encoding="utf-8")
            manual = root / "far manual"
            manual.mkdir()
            (manual / "manifest.yml").write_text("title: Far\n", encoding="utf-8")
            result = subprocess.run(command + ["--manual", f"far={manual}"], capture_output=True, text=True, env=env, cwd=root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            calls = log.read_text(encoding="utf-8")
            self.assertIn("docker|load ", calls)
            self.assertNotIn("|build ", calls)
            self.assertIn(f"{manual}:/manuals/far:ro", calls.splitlines()[-1])
            self.assertIn("--manual far=/manuals/far", calls.splitlines()[-1])

            blocked = subprocess.run(command + ["--engine", "docker"], capture_output=True, text=True,
                                     env={**env, "DOCPUB_TEST_NO_DOCKER": "1"}, cwd=root)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("docker was selected but is unavailable", blocked.stderr)
