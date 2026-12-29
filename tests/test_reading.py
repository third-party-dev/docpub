"""What a reader gets beyond the text: the sidebar of the web pages, the revision, and the book as one file (llms)."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lxml import html

BOOK = {
    "manifest.yml": "title: Book\nversion: 2\nnumber_depth: 1\n{more}parts:\n  - {{id: about, type: md, src: about.md, numbered: false}}\n"
                    "  - {{id: part-one, type: md, src: part.md, numbered: false}}\n  - {{id: a, type: md, src: a.md}}\n  - {{id: b, type: md, src: b.md}}\n",
    "about.md": "# About\n\nSee [the table](b.md#a-table).\n",
    "part.md": '<h1 class="part-opener">Part one</h1>\n\nHello.\n',
    "a.md": "# First\n\n## Twice\n\n## Twice\n\nA `x|y` and *that* <b>word</b>, 2 < 3, some_name.\n\n![A cat](cat.svg)\n\n"
            "```hexdump 0-1=two_bytes\n00000000: 61 62  ab\n```\n\n- one\n\n  ```console\n  $ ls\n  ```\n- two\n\n> **Rule.** Look\n> twice.\n",
    "b.md": "# Second\n\n## A table\n\n| A | B |\n| --- | --- |\n| `a|b` | [first](a.md) |\n".replace("a|b", "a\\|b"),
    "cat.svg": "<svg xmlns='http://www.w3.org/2000/svg'/>",
}


class ReadingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "book"
        self.dir.mkdir()
        self.write()

    def write(self, more=""):
        for name, text in BOOK.items():
            (self.dir / name).write_text(text.format(more=more) if name == "manifest.yml" else text)

    def build(self, target, success=True):
        r = subprocess.run([sys.executable, "-m", "thirdparty_docpub", "build", "--project-root", str(self.dir), "--targets", target],
                           capture_output=True, text=True, env={**os.environ, "SOURCE_DATE_EPOCH": "86400"})
        self.assertEqual(r.returncode == 0, success, r.stdout + r.stderr)
        return r.stderr if not success else self.dir / "outputs/docpub"

    def side(self, page):
        return html.parse(str(self.build("web") / "web" / page)).getroot().find_class("side")[0]

    def test_the_sidebar_folds(self):
        side = self.side("a.html")
        folds = {d.get("data-key"): d.get("open") is not None for d in side.iter("details")}
        self.assertEqual(folds, {"part:part-one": True, "a": True, "b": False})
        group = next(side.iter("details"))
        self.assertEqual([a.text_content() for a in group.iter("a")], ["Part one", "1 First", "Twice", "Twice", "2 Second", "A table"])
        self.assertEqual([a.get("href") for a in side.iter("a") if a.get("aria-current")], ["a.html"])
        self.assertEqual([b.text for b in side.iter("button")], ["Fold all", "Unfold all"])
        self.assertEqual(sum(d.get("open") is not None for d in self.side("index.html").iter("details")), 0)

    def test_a_book_without_parts(self):
        (self.dir / "part.md").write_text("# Plain\n")
        side = self.side("b.html")
        self.assertEqual([d.get("data-key") for d in side.iter("details")], ["a", "b"])
        self.assertEqual(len(side.xpath('.//li[@class="sidebar-part"]')), 4)

    def number_parts(self, more=""):
        manifest = BOOK["manifest.yml"].format(more="number_parts: true\n") + more
        (self.dir / "manifest.yml").write_text(manifest.replace("src: part.md, numbered: false", "src: part.md"))
        (self.dir / "part2.md").write_text('<h1 class="part-opener">Part two</h1>\n\n## Inside\n')
        (self.dir / "c.md").write_text("# Third\n\n## Below\n")

    def test_numbers_of_parts(self):
        self.number_parts("  - {id: part-two, type: md, src: part2.md}\n  - {id: c, type: md, src: c.md}\n")
        out = self.build("web,llms,epub")
        side = html.parse(str(out / "web/a.html")).getroot().find_class("side")[0]
        self.assertEqual([a.text_content() for a in side.iter("a")],
                         ["About", "1 Part one", "1.1 First", "Twice", "Twice", "1.2 Second", "A table", "2 Part two", "2.1 Third", "Below"])
        home = html.parse(str(out / "web/index.html")).getroot().xpath('//main//ol[@class="toc-list"]/li')
        self.assertEqual([li.get("class") for li in home if not li.text_content().startswith("Inside")],
                         ["toc-l1", "toc-l1 toc-part", "toc-l2 toc-chapter", "toc-l3", "toc-l3", "toc-l2 toc-chapter", "toc-l3", "toc-l1 toc-part", "toc-l2 toc-chapter", "toc-l3"])
        self.assertIn("- [1. Part one](#1-part-one)\n- [1.1. First](#11-first)\n", (out / "llms-full.txt").read_text())

    def test_a_numbered_page_outside_of_a_part(self):
        self.number_parts()
        manifest = (self.dir / "manifest.yml").read_text()
        (self.dir / "manifest.yml").write_text(manifest.replace("src: part.md", "src: part.md, numbered: false"))
        self.assertIn("[a] number_parts: this numbered page is in no numbered part", self.build("web", success=False))

    def test_one_file(self):
        text = (self.build("llms") / "llms-full.txt").read_text()
        for part in (
            "# Book\n\nVersion 2.\n", "- [Part one](#part-one)\n- [1. First](#1-first)\n- [2. Second](#2-second)\n",
            "# About\n\nSource: `about.md`\n\nSee [the table](#a-table).\n", "# Part one\n\nSource: `part.md`\n\nHello.\n", "# 1. First\n\nSource: `a.md`\n\n## Twice\n",
            "A `x|y` and *that* **word**, 2 \\< 3, some_name.\n", "[Picture: A cat]\n", "00000000: 61 62  ab\n```\n\nKey: two bytes bytes 0 to 1\n",
            "- one\n\n  ```console\n  $ ls\n  ```\n\n- two\n", "> **Rule.** Look twice.\n", "| A | B |\n| --- | --- |\n| `a\\|b` | [first](#1-first) |\n",
        ):
            self.assertIn(part, text)
        self.assertEqual(text, (self.build("llms") / "llms-full.txt").read_text())

    def test_one_file_with_options(self):
        self.write("llms: {out: all.md, exclude_parts: [b]}\n")
        text = (self.build("llms") / "all.md").read_text()
        self.assertNotIn("Second", text)
        self.assertIn("See the table.", text)
        for wrong in ("{exclude_parts: [gone]}", "{out: ../x}", "{outt: x}"):
            self.write("llms: %s\n" % wrong)
            self.assertIn("llms", self.build("llms", success=False))

    def test_the_revision(self):
        self.assertIn("Built 1970-01-02<", re.sub(r"\s*</p>", "<", (self.build("web") / "web/a.html").read_text()))
        for args in (["init", "-q"], ["add", "."], ["-c", "user.name=x", "-c", "user.email=x@example.org", "commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(self.dir), *args], check=True)
        page = lambda: re.search(r'<p class="built">(.*?)</p>', (self.build("web") / "web/a.html").read_text())[1]
        self.assertRegex(page(), r"^Built 1970-01-02 from [0-9a-f]{12}$")
        (self.dir / "other.txt").write_text("not a part of the book")
        self.assertRegex(page(), r"[0-9a-f]{12}$")
        (self.dir / "a.md").write_text("# New\n")
        self.assertRegex(page(), r"[0-9a-f]{12} with changes$")
        self.assertRegex((self.build("llms") / "llms-full.txt").read_text(), r"Version 2, built from [0-9a-f]{12} with changes\.\n")


if __name__ == "__main__":
    unittest.main()
