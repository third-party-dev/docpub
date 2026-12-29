"""The whole book as one Markdown file, for programs that read text: language models above all.

Each page begins with a heading of the first level and a line `Source: FILE`, so that the file can be cut into pages, and
whoever read something in it can say where. Links lead to headings of the same file, by the names that GitHub gives them.
"""

import re
from pathlib import Path

from .assemble import HEAD, has_class
from .plain import INLINE, Format, clean

DEFAULT = "llms-full.txt"
FILENAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]*")
BLOCKS = {"p", "ul", "ol", "pre", "dl", "blockquote", "table", "div", "figure", "section", "aside", *HEAD}


def options(manifest):
    entry = manifest.get("llms") or {}
    if not isinstance(entry, dict) or set(entry) - {"out", "exclude_parts"}:
        raise ValueError("llms in the manifest takes out and exclude_parts")
    if not FILENAME.fullmatch(entry.get("out", DEFAULT)):
        raise ValueError(f"invalid llms output filename {entry['out']!r}")
    if not isinstance(entry.get("exclude_parts", []), list):
        raise ValueError("llms exclude_parts must be a list of part IDs")
    return entry.get("out", DEFAULT), set(entry.get("exclude_parts", []))


def slug(title, used):
    name = re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")
    count = used.get(name, -1) + 1
    used[name] = count
    return f"{name}-{count}" if count else name


def fenced(text, language=""):
    ticks = "`" * max(3, 1 + max((len(run) for run in re.findall(r"`+", text)), default=0))
    return [ticks + language, *text.rstrip("\n").split("\n"), ticks]


class Markdown(Format):
    def __init__(self, destinations):
        super().__init__()
        self.destinations = destinations
        self.depth = 0  # of tables: a cell has only one line

    def escape(self, value):
        value = value.replace("\u200b", "").replace("\u00a0", " ")
        value = re.sub(r"([\\`*_\[\]<])", r"\\\1", value)
        value = re.sub(r"(?<=\w)\\_(?=\w)", "_", value)
        return value.replace("|", "\\|") if self.depth else value

    def paragraph(self, value):
        value = re.sub(r"[ \t]*\n[ \t]*(?!$)", " ", value.strip()) if "  \n" not in value else value.strip()
        if value:
            self.emit(re.sub(r"^(#+ |[-+] |\d+[.)] |>)", r"\\\1", value), "")

    def heading(self, element, value):
        self.emit("#" * int(element.tag[1]) + " " + value.strip(), "")

    def literal(self, value):
        self.emit(*fenced(value), "")

    def mark(self, element, value):
        tag = element.tag
        if tag in {"code", "kbd", "samp"}:
            text = element.text_content().replace("\n", " ")
            if self.depth:
                text = text.replace("|", "\\|")
            ticks = "`" * (1 + max((len(run) for run in re.findall(r"`+", text)), default=0))
            space = " " if text.startswith("`") or text.endswith("`") else ""
            return ticks + space + text + space + ticks if text else ""
        if not value.strip():
            return " " if value and tag != "br" else "<br>" if tag == "br" and self.depth else "  \n" if tag == "br" else ""
        if tag in {"strong", "b", "em", "i", "var"}:
            sign = "**" if tag in {"strong", "b"} else "*"
            inner = value.strip()
            return value[:len(value) - len(value.lstrip())] + sign + inner + sign + value[len(value.rstrip()):]
        if tag == "sup":
            return "^" + value
        if tag == "a" and (href := element.get("href")):
            if href.startswith("#"):
                href = self.destinations.get(href[1:])
                return f"[{value}](#{href})" if href else value
            return f"[{value}]({href})"
        return value

    def walk(self, element):
        tag = element.tag
        if tag == "pre" and not has_class(element, "api-signature"):
            kind = re.search(r"\bcode-(\S+)", element.get("class") or "")
            language = kind[1] if kind else "console" if has_class(element, "console") else "text"
            text = re.sub(r"(?m)^\$\u00a0", "$ ", element.text_content())  # the prompt, as fences.console writes it
            self.emit(*fenced(text, language), "")
        elif tag in {"img", "svg"}:
            self.picture(element)
        elif tag == "p" and len(element) == 1 and element[0].tag == "img" and not (element.text or "").strip() and not (element[0].tail or "").strip():
            self.picture(element[0])
        elif tag == "p" and has_class(element, "hexkey"):
            self.paragraph("Key: " + self.inline(element))
        elif tag == "figcaption":
            self.paragraph("Caption: " + self.inline(element).strip())
        else:
            super().walk(element)

    def picture(self, element):
        label = element.get("alt") or element.get("aria-label") or ""
        if label:
            self.paragraph("[Picture: " + self.escape(label) + "]")

    def inline(self, element):
        for child in element.iter("img"):
            label = child.get("alt") or ""
            child.tag, child.text = "span", f"[Picture: {label}]" if label else ""
        return super().inline(element)

    def nested(self, walk, first, rest):
        """What `walk` emits, each line with a prefix."""
        outer, self.lines = self.lines, []
        walk()
        inner, self.lines = self.lines, outer
        while inner and not inner[-1]:
            inner.pop()
        lines = "\n".join(inner).split("\n") if inner else [""]
        self.emit(*((first if i == 0 else rest) + line if line or i == 0 else rest.rstrip() for i, line in enumerate(lines)))

    def blocks(self, element):
        """The content of an item, a box or a definition: text by itself is a paragraph."""
        run = element.makeelement("p")
        run.text = element.text

        def flush():
            nonlocal run
            self.paragraph(self.inline(run))
            run = element.makeelement("p")
        for child in list(element):
            tail, child.tail = child.tail, None
            if child.tag in BLOCKS:
                flush()
                self.walk(child)
                run.text = tail
            else:
                run.append(child)
                child.tail = tail
        flush()

    def list_block(self, element):
        number = int(element.get("start", "1"))
        items = [item for item in element if item.tag == "li"]
        loose = any(item.find("p") is not None for item in items)
        for item in items:
            first = f"{number}. " if element.tag == "ol" else "- "
            self.nested(lambda item=item: self.blocks(item), first, " " * len(first))
            number += 1
            if loose:
                self.emit("")
        if not loose:
            self.emit("")

    def definitions(self, element):
        for child in element:
            if child.tag == "dt":
                self.emit("- **" + self.inline(child).strip() + "**", "")
            elif child.tag == "dd":
                self.nested(lambda child=child: self.blocks(child), "  ", "  ")
                self.emit("")

    def table(self, element):
        rows = [[cell for cell in row if cell.tag in {"td", "th"}] for row in element.xpath(".//tr")]
        if not rows:
            return
        self.depth += 1
        width = max(map(len, rows))
        lines = [[re.sub(r"\s*\n\s*", " ", self.inline(cell).strip()) for cell in row] + [""] * (width - len(row)) for row in rows]
        self.depth -= 1
        self.emit("| " + " | ".join(lines[0]) + " |", "|" + " --- |" * width)
        self.emit(*("| " + " | ".join(line) + " |" for line in lines[1:]), "")

    def quotation(self, element):
        self.nested(lambda: self.blocks(element), "> ", "> ")
        self.emit("")


def render(book, out, *, source=lambda part: None, revision=None):
    """Write the file. `source` names the file of a page, as the project knows it."""
    name, excluded = options(book.meta)
    if unknown := excluded - book.known.keys():
        raise ValueError(f"unknown llms part {min(unknown)!r}")
    parts = [part for part in book.parts if part.id not in excluded]
    meta = book.meta
    numbers = {entry["id"]: entry["num"] for entry in book.outline}
    used, destinations, titles = {}, {}, {}
    slug(meta["title"], used)
    slug("Contents", used)
    for part in parts:
        for element in list(part.root.iter("span")):
            if has_class(element, "secnum"):
                element.drop_tree()
        heads = list(part.root.iter(*HEAD))
        here = None
        if not heads or heads[0].tag != "h1":
            here = titles[part.id] = part.title or part.id
            destinations[part.id] = here = slug(here, used)
        waiting = [part.id]
        for element in part.root.iter():
            if element.tag in HEAD:
                number = numbers.get(element.get("id"))
                if number:
                    element.text = f"{number}. " + (element.text or "").lstrip()
                here = slug(element.text_content(), used)
                for identity in waiting:
                    destinations.setdefault(identity, here)
                waiting = []
            if isinstance(element.tag, str) and element.get("id"):
                if here:
                    destinations[element.get("id")] = here
                else:
                    waiting.append(element.get("id"))
    text = Markdown(destinations)
    text.emit("# " + text.escape(meta["title"]), "")
    if meta.get("subtitle"):
        text.emit(text.escape(meta["subtitle"]), "")
    facts = [f"Version {meta['version']}" if meta.get("version") else "", f"by {meta['author']}" if meta.get("author") else "",
             f"built from {revision}" if revision else ""]
    if any(facts):
        text.emit(text.escape(", ".join(filter(None, facts))) + ".", "")
    text.emit("This is the whole book in one file. Each page begins with a heading of the first level, followed by a line that begins with "
              "`Source:` and names the file that it was made from. A picture is given by its description.", "", "## Contents", "")
    for part in parts:
        head = next(iter(part.root.iter("h1")), None)
        title = re.sub(r"\s+", " ", head.text_content()).strip() if head is not None else titles[part.id]
        text.emit(f"- [{text.escape(title)}](#{destinations[part.id]})")
    for part in parts:
        text.emit("")
        where = source(part)
        note = [f"Source: `{where}`", ""] if where else []
        begun = len(text.lines)
        if part.id in titles:
            text.emit("# " + text.escape(titles[part.id]), "", *note)
        for element in part.root.xpath(".//style | .//script | .//nav"):
            element.drop_tree()
        text.walk(part.root)
        if note and part.id not in titles:
            at = next(i for i in range(begun, len(text.lines)) if text.lines[i].startswith("# "))
            text.lines[at + 2:at + 2] = note
    result = re.sub(r"\n{3,}", "\n\n", "\n".join(line.rstrip() if not line.endswith("  \n") else line for line in text.lines)).strip() + "\n"
    Path(out, name).write_text(result, encoding="utf-8")
