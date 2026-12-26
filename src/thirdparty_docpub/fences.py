"""Mark up Markdown code fences and boxes. How they look is left to CSS.

* ```hexdump 0-7=length 8-64=text``` marks byte ranges (decimal or 0x hex, both ends included) of an
  `xxd -g1` dump in both columns, and adds a key below it. `_` in a label is a space.
* ```console``` marks prompts and what is typed after them.
* Any other language that Pygments knows gets token classes with the prefix `t-`.
* A block quote that begins with **The question.**, **Rule.** (or **Rule 3.**), **Aside.** or **Story.** becomes a box.
* A paragraph that ends with a colon before code or a table gets the class `lead-in`, to keep them on one page.
"""
import re
from html import escape

from pygments import highlight as pygmentize
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

DUMP_LINE = re.compile(r"([0-9a-f]+): ((?:[0-9a-f]{2} ?){1,16})( *)(.*)", re.S)
RANGE = re.compile(r"(0x[0-9a-fA-F]+|\d+)(?:-(0x[0-9a-fA-F]+|\d+))?=(\S+)")
KINDS = 6


def ranges(attrs):
    found = []
    for i, word in enumerate(attrs.split()):
        m = RANGE.fullmatch(word)
        if not m:
            raise ValueError(f"hexdump: expected FIRST-LAST=label, not {word!r}")
        first = int(m[1], 0)
        last = int(m[2], 0) if m[2] else first
        if last < first:
            raise ValueError(f"hexdump: the range {word!r} is reversed")
        found.append((first, last, i % KINDS + 1, m[3].replace("_", " ")))
    return found


def runs(cells, start, marks, gap):
    """Join the cells of one line, with a span around each run of bytes in the same range."""
    out, open_kind = [], None
    for i, cell in enumerate(cells):
        kind = next((k for a, b, k, _ in marks if a <= start + i <= b), None)
        if kind != open_kind and open_kind is not None:
            out.append("</span>")
        if i:
            out.append(gap)
        if kind != open_kind and kind is not None:
            out.append(f'<span class="r{kind}">')
        out.append(escape(cell))
        open_kind = kind
    if open_kind is not None:
        out.append("</span>")
    return "".join(out)


def hexdump(code, attrs):
    marks = ranges(attrs)
    lines = []
    for line in code.rstrip("\n").split("\n"):
        m = DUMP_LINE.fullmatch(line)
        if not m:
            lines.append(escape(line))
            continue
        start, cells = int(m[1], 16), m[2].split()
        space = " " * (len(m[2]) - len(m[2].rstrip())) + m[3]
        lines.append(f'<span class="off">{m[1]}:</span> {runs(cells, start, marks, " ")}{space}'
                     f'{runs(list(m[4]), start, marks, "")}')
    html = '<pre class="hexdump"><code>' + "\n".join(lines) + "\n</code></pre>\n"
    if marks:
        key = "; ".join(f'<span class="r{k}">{escape(label)}</span> '
                        + (f"byte {a}" if a == b else f"bytes {a} to {b}") for a, b, k, label in marks)
        html += f'<p class="hexkey">{key}</p>\n'
    return html


WIDE, LONG = 86, 97  # characters: what fits in print, and what fits in the smaller type of a wide block


def console(code):
    lines, widest = [], 0
    for line in code.rstrip("\n").split("\n"):
        if line.startswith("$ "):
            lines.append(f'<span class="prompt">$\u00a0</span><span class="cmd">{escape(line[2:])}</span>')
        else:
            widest = max(widest, len(line))
            # a line that has to be broken anyway goes on indented, so that the next one can be told apart
            lines.append(f'<span class="long">{escape(line)}</span>' if len(line) > LONG else escape(line))
    kind = "console wide" if widest > WIDE else "console"
    return f'<pre class="{kind}"><code>' + "\n".join(lines) + "\n</code></pre>\n"


def highlight(code, lang, attrs):
    if lang == "hexdump":
        # markdown-it uses the result as is only if it begins with <pre, which this one does
        return hexdump(code, attrs)
    if lang == "console":
        return console(code)
    try:
        lexer = get_lexer_by_name(lang, stripnl=False) if lang and lang != "text" else None
    except ClassNotFound:
        lexer = None
    if lexer is None:
        return ""
    body = pygmentize(code, lexer, HtmlFormatter(nowrap=True, classprefix="t-"))
    return f'<pre class="code-{escape(lang, quote=True)}"><code>{body}</code></pre>\n'


BOX = re.compile(r"<blockquote>(\s*<p><strong>)(The question|Rule(?: \d+)?|Aside|Story)\.")
BOX_CLASS = {"T": "question", "R": "rule", "A": "aside", "S": "story"}


LEAD_IN = re.compile(r"<p>((?:(?!</p>).)*:)</p>(\s*<(?:pre|table))", re.S)


def mark_boxes(html):
    html = LEAD_IN.sub(r'<p class="lead-in">\1</p>\2', html)
    return BOX.sub(lambda m: f'<blockquote class="box box-{BOX_CLASS[m[2][0]]}">{m[1]}{m[2]}.', html)
