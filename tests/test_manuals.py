"""Manuals from other repositories: --manual NAME=DIR and {manual: NAME} in a manifest."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from thirdparty_docpub import assemble

ROOT = Path(__file__).resolve().parents[1]


class ManualTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.addCleanup(assemble.ERRORS.clear)
        for path, text in {
            "book/one.md": "# One\n",
            "book/index.md": "# Same name\n",
            "far/index.md": "# Far index\n\nSee [the next](sub/next.md#here).\n",
            "far/sub/next.md": "# Next\n\n## Here\n\n![x](x.svg)\n",
            "far/sub/x.svg": "<svg xmlns='http://www.w3.org/2000/svg'/>",
            "far/about.md": "# About\n",
            "far/manifest.yml": "title: Far\nparts:\n"
                                "  - {id: about, type: md, src: about.md}\n"
                                "  - {id: index-page, type: md, src: index.md}\n"
                                "  - {id: next, type: md, src: sub/next.md, numbered: false}\n",
        }.items():
            (self.dir / path).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / path).write_text(text)
        self.manuals = {"far": self.dir / "far"}

    def take(self, *entries, manuals=None):
        own = [{"id": "one", "type": "md", "src": "one.md"}]
        return assemble.take_in_manuals({"title": "Book", "parts": own + list(entries)},
                                        self.manuals if manuals is None else manuals)

    def ids(self, manifest):
        return [part["id"] for part in manifest["parts"]]

    def test_links_and_pictures_of_a_manual_survive(self):
        manifest = self.take({"manual": "far", "skip": ["about"]})
        self.assertEqual(self.ids(manifest), ["one", "far-index-page", "far-next"])
        book = assemble.assemble(manifest, "web", self.dir / "book", str(self.dir / "build"))
        self.assertEqual(assemble.ERRORS, [])
        self.assertEqual([a.get("href") for a in book.parts[1].root.iter("a")], ["#far-next--here"])
        self.assertEqual(book.assets["x.svg"], (self.dir / "far/sub/x.svg").resolve())
        self.assertEqual([part.numbered for part in book.parts], [True, True, False])

    def test_a_manual_in_pieces(self):
        manifest = self.take({"manual": "far", "parts": ["next"]}, {"id": "mid", "type": "md", "src": "index.md"},
                             {"manual": "far", "parts": ["index-page"], "skip": ["about"]})
        self.assertEqual(self.ids(manifest), ["one", "far-next", "mid", "far-index-page"])

    def test_problems_stop_the_build(self):
        for entries, manuals, message in [
            ([{"manual": "far"}], {}, "--manual far=DIR"),
            ([{"manual": "far", "parts": ["next"]}], None, "neither taken in nor in a skip list: about, index-page"),
            ([{"manual": "far", "skip": ["gone"]}], None, "no part 'gone'"),
        ]:
            with self.assertRaisesRegex(ValueError, message):
                self.take(*entries, manuals=manuals)

    def build(self, *options, success=True):
        r = subprocess.run([sys.executable, "-m", "thirdparty_docpub", "build", "--project-root", str(self.dir / "book"),
                            "--targets", "web", "--out", str(self.dir / "out"), *options], capture_output=True, text=True)
        self.assertEqual(r.returncode == 0, success, r.stdout + r.stderr)
        return r.stderr

    def test_a_project_takes_in_a_manual_outside_it(self):
        far = f"--manual=far={self.dir}/far"
        (self.dir / "book/manifest.yml").write_text(
            "title: Book\nparts:\n  - {id: one, type: md, src: one.md}\n  - {manual: far, skip: [about]}\n")
        self.build(far)
        self.assertTrue((self.dir / "out/web/far-next.html").is_file())
        self.assertTrue((self.dir / "out/web/assets/x.svg").is_file())
        self.assertIn("--manual far=DIR", self.build(success=False))
        # The rules of the manual are its own; those of the project are not for it.
        (self.dir / "book/.publishignore").write_text("*.svg\n")
        self.build(far)
        (self.dir / "far/.publishignore").write_text("*.svg\n")
        self.assertIn("excluded by publishing rules", self.build(far, success=False))

    def test_a_manual_alone_has_the_themes_of_the_project(self):
        (self.dir / "book/style").mkdir()
        (self.dir / "book/style/book.css").write_text("p { color: teal }")
        with (self.dir / "far/manifest.yml").open("a") as f:
            f.write("theme: ../style/book.css\n")
        self.build("--manifest", "far", f"--manual=far={self.dir}/far")
        self.assertIn("teal", (self.dir / "out/web/style.css").read_text())

    def test_a_file_outside_the_project_and_its_manuals_is_refused(self):
        (self.dir / "book/manifest.yml").write_text("title: Book\nparts:\n  - {id: x, type: md, src: ../far/index.md}\n")
        self.assertIn("outside the project", self.build(success=False))

    def test_a_wrong_pointer_is_refused(self):
        for pointer in ("far", "=x", f"far={self.dir}/book", f"far={self.dir}/nowhere"):
            self.assertIn("expected NAME=DIR", self.build("--manual", pointer, success=False))
            r = subprocess.run([ROOT / "bin/docpub", "build", "--manual", pointer], capture_output=True, text=True)
            self.assertEqual((r.returncode, "expected NAME=DIR" in r.stderr), (2, True), r.stderr)


if __name__ == "__main__":
    unittest.main()
