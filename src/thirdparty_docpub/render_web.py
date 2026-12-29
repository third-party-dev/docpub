import os, shutil
from html import escape
from jinja2 import Template
from .assemble import serialize, toc_html, toc_entries, retarget
from .render_pdf import read, theme_css


PART_OPENER = "part-opener"
TOOLS = ('<div class="side-tools" hidden><button type="button" data-fold="all">Fold all</button>'
         '<button type="button" data-fold="none">Unfold all</button></div>')


def fold(key, summary, rows, opened, tag="ul"):
    """A branch of the sidebar. The key is how side.js remembers from page to page whether it is open."""
    return (f'<details data-key="{escape(key, quote=True)}"{" open" if opened else ""}><summary>{summary}</summary>'
            f'<{tag}>{rows}</{tag}></details>')


def source_tree(part, pages, current, headings):
    tree = {}
    for page in pages:
        node = tree
        segments = page.spec["source_path"].split("/")
        for folder in segments[:-1]:
            node = node.setdefault(folder, {})
        node[segments[-1]] = page

    def render(node, path):
        rows = []
        active = False
        for label, value in node.items():
            if isinstance(value, dict):
                children, contains_current = render(value, f"{path}/{label}")
                rows.append(f"<li>{fold(f'{path}/{label}', escape(label), children, contains_current)}</li>")
            else:
                contains_current = value.id == current
                selected = ' aria-current="page"' if contains_current else ""
                rows.append(f'<li><a href="{value.id}.html"{selected}>{escape(label)}</a></li>')
            active = active or contains_current
        return "".join(rows), active

    content, active = render(tree, part.id)
    active = active or part.id == current
    selected = ' aria-current="page"' if part.id == current else ""
    overview = f'<li><a href="{part.id}.html"{selected}>Overview</a></li>'
    sections = "".join(f'<li><a href="{part.id}.html#{heading["id"]}">{escape(heading["title"])}</a></li>'
                       for heading in headings if heading["level"] > 1)
    return fold(part.id, escape(part.title), overview + sections + content, active), active


def opens_part(part):
    """Whether this page begins a part of the book: its title has the class part-opener."""
    return any(PART_OPENER in (h.get("class") or "").split() for h in part.root.iter("h1"))


def sidebar_html(book, current=None):
    headings = {}
    for heading in toc_entries(book):
        headings.setdefault(heading["part"], []).append(heading)
    children = {}
    for page in book.parts:
        children.setdefault(page.spec.get("api_parent"), []).append(page)

    def link(part, label, heading=None):
        selected = ' aria-current="page"' if part.id == current and heading is None else ""
        return f'<a href="{part.id}.html{"#" + heading["id"] if heading else ""}"{selected}>{label}</a>'

    def api_branch(page):
        active = page.id == current
        title = escape(page.title)
        nested = [api_branch(child) for child in children.get(page.id, ())]
        if nested:
            opened = active or any(contains_current for _, contains_current in nested)
            rows = f'<li>{link(page, "Overview")}</li>' + "".join(f"<li>{markup}</li>" for markup, _ in nested)
            return fold(page.id, title, rows, opened), opened
        return link(page, title), active

    def label(heading):
        number = f'<span class="num">{escape(heading["num"])}</span> ' if heading["num"] else ""
        return number + escape(heading["title"])

    def chapter(part):
        """The markup of a page with its sections, and whether it is the current one."""
        own = headings.get(part.id, [])
        if part.kind == "api-page":
            return api_branch(part)
        files = [page for page in book.parts if page.spec.get("source_index") == part.id]
        if files:
            return source_tree(part, files, current, own)
        if not own:
            return "", part.id == current
        title, sections = own[0], own[1:]
        if not sections:
            return link(part, label(title)), part.id == current
        rows = "".join(f'<li class="toc-l{h["level"]}">{link(part, label(h), h)}</li>' for h in sections)
        return fold(part.id, link(part, label(title)), rows, part.id == current, "ol"), part.id == current

    groups = [(None, [])]  # what begins a part, and the chapters of it; before the first part there is none
    for part in book.parts:
        if part.spec.get("api_parent") or "source_path" in part.spec:
            continue
        if opens_part(part):
            groups.append((part, []))
        else:
            groups[-1][1].append(chapter(part))
    rows = []
    for opener, chapters in groups:
        inner = "".join(f'<li class="side-chapter">{markup}</li>' for markup, _ in chapters if markup)
        if opener is None:
            rows.append(inner.replace('class="side-chapter"', 'class="sidebar-part"'))
            continue
        active = opener.id == current or any(contains_current for _, contains_current in chapters)
        title = link(opener, escape(opener.title))
        rows.append(f'<li class="sidebar-part side-group">{fold("part:" + opener.id, title, inner, active, "ol") if inner else title}</li>')
    return TOOLS + '<ol class="toc-list">' + "".join(rows) + "</ol>"


def render(book, root, build, out):
    m = book.meta
    d = os.path.join(out, "web")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "assets"))
    css = "\n".join(read(root, "themes", f) for f in ("common.css", "web.css")) + "\n" + theme_css(book, root)
    open(os.path.join(d, "style.css"), "w").write(css)
    open(os.path.join(d, "site.js"), "w").write(read(root, "templates", "site.js"))
    for name, src in book.assets.items():
        shutil.copy(src, os.path.join(d, "assets", name))
    tpl = Template(read(root, "templates", "web.html.j2"))
    m = {**m, "side_script": read(root, "templates", "side.js")}
    parts = book.parts
    for i, p in enumerate(parts):
        sidebar = sidebar_html(book, p.id)
        retarget(p.root, book, ".html", p.id)
        sections = [heading for heading in book.outline
                    if heading["part"] == p.id and heading["level"] == 2 and not heading["skip"]]
        page_outline = ""
        if p.kind == "api-page" and sections:
            links = "".join(f'<li><a href="#{section["id"]}">{escape(section["title"])}</a></li>'
                            for section in sections)
            page_outline = f'<nav class="page-outline" aria-label="On this page"><ul>{links}</ul></nav>'
        html = tpl.render(meta=m, title=f"{p.title} - {m['title']}", sidebar=sidebar, body=serialize(p.root), page_outline=page_outline,
                          prev=parts[i - 1] if i else None, next=parts[i + 1] if i + 1 < len(parts) else None, index=False)
        open(os.path.join(d, p.id + ".html"), "w", encoding="utf-8").write(html)
    home = tpl.render(meta=m, title=m["title"], sidebar=sidebar_html(book), body=f"<h1 class='h1'>{m['title']}</h1><p>{m.get('subtitle','')}</p>"
                      + toc_html(book, ext=".html"), prev=None, next=parts[0] if parts else None, index=True)
    open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(home)
