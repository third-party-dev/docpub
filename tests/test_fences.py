"""Code fences, boxes, and links to chapters of other books."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import assemble
import fences
import lxml.html as LH

DUMP = ("00000000: 67 6f 6f 64 20 6d 6f 72 6e 69 6e 67 2c 20 79 6f  good morning, yo\n"
        "00000010: 3c 26                                            <&\n")


class FenceTests(unittest.TestCase):
    def test_dump_text_is_unchanged_and_ranges_cover_both_columns(self):
        out = LH.fragment_fromstring(fences.highlight(DUMP, "hexdump", "0-3=first 0x4-0x10=the_rest"), create_parent="div")
        self.assertEqual(out.find("pre").text_content(), DUMP)
        text = lambda kind: [e.text_content() for e in out.find("pre").iterfind(f".//span[@class='{kind}']")]
        self.assertEqual(text("r1"), ["67 6f 6f 64", "good"])
        self.assertEqual(text("r2"), ["20 6d 6f 72 6e 69 6e 67 2c 20 79 6f", " morning, yo", "3c", "<"])
        self.assertEqual(out.find("p").text_content(), "first bytes 0 to 3; the rest bytes 4 to 16")

    def test_wrong_ranges_are_errors(self):
        for attrs in ("0-3", "3-0=x", "a-b=x"):
            with self.assertRaises(ValueError):
                fences.highlight(DUMP, "hexdump", attrs)

    def test_other_languages(self):
        self.assertIn('<span class="cmd">a &lt; b</span>\nout', fences.highlight("$ a < b\nout\n", "console", ""))
        self.assertIn('class="t-', fences.highlight("import json\n", "python", ""))
        self.assertEqual(fences.highlight("x\n", "no-such-language", ""), "")

    def test_wide_output(self):
        narrow, wide, broken = ("$ x\n" + "y" * n + "\n" for n in (86, 87, 98))
        self.assertIn('class="console">', fences.highlight(narrow, "console", ""))
        self.assertIn('class="console wide">', fences.highlight(wide, "console", ""))
        out = LH.fromstring(fences.highlight(broken, "console", ""))
        self.assertEqual(out.text_content(), broken.replace("$ ", "$\u00a0"))
        self.assertEqual(len(out.findall(".//span[@class='long']")), 1)

    def test_boxes(self):
        for lead, kind in (("The question", "question"), ("Rule", "rule"), ("Rule 12", "rule"), ("Aside", "aside"), ("Story", "story")):
            self.assertIn(f'class="box box-{kind}"', fences.mark_boxes(f"<blockquote>\n<p><strong>{lead}.</strong> x"))
        self.assertNotIn("class", fences.mark_boxes("<blockquote>\n<p><strong>Ruler.</strong> x"))

    def test_lead_in(self):
        self.assertIn('<p class="lead-in">b <em>c</em>:</p>', fences.mark_boxes("<p>a:</p>\n<p>b <em>c</em>:</p>\n<pre>"))
        self.assertIn("<p>a:</p>", fences.mark_boxes("<p>a:</p>\n<p>b</p>\n<pre>"))


class OtherBookTests(unittest.TestCase):
    def build(self, extra):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "a.md").write_text("# A\n\nSee [the B chapter](b.md#x).\n")
            (d / "b.md").write_text("# B\n")
            (d / "two.yml").write_text("title: Book Two\nparts: [{id: a, type: md, src: a.md}, {id: b, type: md, src: b.md}]\n")
            assemble.ERRORS.clear()
            self.addCleanup(assemble.ERRORS.clear)
            manifest = {"title": "Book One", "parts": [{"id": "a", "type": "md", "src": "a.md"}], **extra}
            book = assemble.assemble(manifest, "web", str(d), str(d / "build"))
            return book.parts[0].root, list(assemble.ERRORS)

    def test_link_names_the_other_book(self):
        root, errors = self.build({"other_books": ["two.yml"]})
        self.assertEqual(errors, [])
        self.assertIn("See the B chapter (in Book Two).", root.text_content())
        self.assertIsNone(root.find(".//a"))

    def test_link_without_other_books_is_an_error(self):
        self.assertEqual(len(self.build({})[1]), 1)


if __name__ == "__main__":
    unittest.main()
