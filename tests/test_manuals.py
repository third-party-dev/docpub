"""Manuals from other repositories: --manual NAME=DIR and {manual: NAME} in a manifest."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import assemble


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

    def test_build_script_refuses_a_wrong_pointer(self):
        for pointer in ("far", "=x", f"far={self.dir}/book", f"far={self.dir}/nowhere"):
            r = subprocess.run([ROOT / "build.sh", "--manual", pointer], capture_output=True, text=True)
            self.assertEqual((r.returncode, "expected NAME=DIR" in r.stderr), (1, True), r.stderr)


if __name__ == "__main__":
    unittest.main()
