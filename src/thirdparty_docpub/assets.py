"""Collect project assets and rewrite paths for the published document."""

import re
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

import tinycss2

from .assemble import origin


class ProjectAssets:
    def __init__(self, project, book, build):
        self.project = project
        self.book = book
        self.build = build
        self.stylesheets = {}

    def asset_path(self, value, base, location, *, generated=False):
        url = urlsplit(value)
        if url.scheme == "file":
            raise ValueError(f"[{location}] use project-relative paths for local assets")
        if not url.path or url.scheme or url.netloc:
            return None
        source = Path(unquote(url.path))
        if generated and source.is_absolute() and source.resolve().is_relative_to(self.build / "gen"):
            return source.resolve()
        if source.is_absolute():
            return self.project.require(self.project.root / str(source).lstrip("/"), f"[{location}] asset")
        for directory in dict.fromkeys((base, self.project.base, self.project.base / "assets")):
            candidate = directory / source
            if candidate.exists() or candidate.is_symlink() or self.project.ignored(candidate):
                return self.project.require(candidate, f"[{location}] asset")
        raise ValueError(f"[{location}] missing asset {value}")

    def register(self, path, location):
        name = path.name
        if name in self.book.assets and self.book.assets[name] != self.stylesheets.get(path, path):
            raise ValueError(f"[{location}] asset name clash: {name} ({self.book.assets[name]} and {path})")
        if path.suffix.lower() == ".css" and path not in self.stylesheets:
            stage = self.build / "styles" / self.book.target / name
            stage.parent.mkdir(parents=True, exist_ok=True)
            self.stylesheets[path] = stage
            self.book.assets[name] = stage
            stage.write_text(self.css(path.read_text(encoding="utf-8"), path.parent, location, packaged=True),
                             encoding="utf-8")
        else:
            self.book.assets[name] = self.stylesheets.get(path, path)
        return name

    def link(self, value, base, location, *, generated=False, packaged=False):
        path = self.asset_path(value, base, location, generated=generated)
        if path is None:
            return value
        url = urlsplit(value)
        name = self.register(path, location)
        target = name if packaged else "assets/" + name
        return urlunsplit(("", "", target, url.query, url.fragment))

    def css(self, source, base, location, *, packaged=False):
        def updated(value):
            return self.link(value, base, location, packaged=packaged)

        def visit(tokens):
            for token in tokens:
                if token.type == "url":
                    token.value = updated(token.value)
                    token.representation = f'url({quote(token.value)})'
                elif token.type == "function" and token.lower_name == "url":
                    if len(token.arguments) == 1 and token.arguments[0].type == "string":
                        change_string(token.arguments[0])
                elif hasattr(token, "content") and token.content:
                    visit(token.content)
                elif token.type == "function":
                    visit(token.arguments)

        def change_string(token):
            token.value = updated(token.value)
            token.representation = quote(token.value)

        tokens = tinycss2.parse_component_value_list(source)
        for index, token in enumerate(tokens):
            if token.type == "at-keyword" and token.lower_value == "import":
                first = next((item for item in tokens[index + 1:] if item.type not in {"whitespace", "comment"}), None)
                if first and first.type == "string":
                    change_string(first)
        visit(tokens)
        return tinycss2.serialize(tokens)

    def collect(self, part):
        for element in part.root.iter():
            if not isinstance(element.tag, str):
                continue
            base, location = origin(element, part)
            if element.tag == "style" and element.text:
                element.text = self.css(element.text, base, location)
            if style := element.get("style"):
                element.set("style", self.css(style, base, location))
            if self.book.target == "epub" and element.get("data-source-download") is not None:
                continue
            if srcset := element.get("srcset"):
                element.set("srcset", self.srcset(srcset, base, location))
            for attr in ("src", "poster", "data", "href", "xlink:href"):
                value = element.get(attr, "")
                if not value or value.startswith(("#", "@")) or (attr == "data" and element.tag != "object"):
                    continue
                if attr == "href" and element.tag == "a":
                    url = urlsplit(value)
                    if not url.path or url.path.startswith("/") or url.scheme or url.netloc:
                        continue
                element.set(attr, self.link(value, base, location,
                                            generated=element.get("data-source-download") is not None))
        if self.book.target == "epub":
            for download in part.root.xpath('.//a[@data-source-download]'):
                download.text = download.get("download", "Source file")
                download.drop_tag()

    def srcset(self, value, base, location):
        candidates = []
        while value := value.lstrip(", \t\r\n\f"):
            url = re.match(r"\S+", value)[0]
            value = value[len(url):]
            if url.endswith(","):
                description = ""
                url = url.rstrip(",")
            else:
                description, _, value = value.partition(",")
            candidates.append(self.link(url, base, location) + description)
        return ", ".join(candidates)

    def theme(self, name="theme"):
        theme = self.book.meta.get(name)
        if theme is None:
            return (Path(__file__).parent / "themes/theme.css").read_text(encoding="utf-8")
        path = self.project.require(self.project.theme_path(theme), name)
        return self.css(path.read_text(encoding="utf-8"), path.parent, name)


def quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\a ") + '"'
