"""Resolve inputs against the consuming project and apply its publishing rules."""

import os
import re
import shutil
from pathlib import Path

from pathspec import GitIgnoreSpec


class Project:
    def __init__(self, root, manifest, output, work, manuals=None):
        self.root = root
        self.roots = [*(manuals or {}).values(), root]  # a manual may be a folder of the project: then it is asked first
        self.manifest = manifest
        self.base = manifest.parent
        self.excluded = (output, work)
        self.ignore = {place: self.rules(place) for place in self.roots}

    @staticmethod
    def rules(root):
        ignore = root / ".publishignore"
        if ignore.exists() and not ignore.resolve().is_relative_to(root):
            raise ValueError(".publishignore resolves outside the project")
        rules = ignore.read_text(encoding="utf-8").splitlines() if ignore.exists() else []
        return GitIgnoreSpec.from_lines(rules)

    def place(self, path):
        """The project or the manual that has this file."""
        for root in self.roots:
            if path.is_relative_to(root):
                return root
        raise ValueError(f"input lies outside the project: {path}")

    def theme_path(self, name):
        """A manual that is built alone gets its themes from the project, as if its folder were in the project root."""
        return Path(os.path.normpath((self.base if self.base.is_relative_to(self.root) else self.root / "manual") / name))

    def relative(self, path):
        # Normalize dot segments before checking the logical spelling and its target.
        path = Path(os.path.abspath(path))
        return path.relative_to(self.place(path))

    def ignored(self, path):
        resolved = path.resolve()
        for candidate in (Path(os.path.abspath(path)), resolved):
            try:
                relative = self.relative(candidate)
            except ValueError:
                return True
            ignore = self.ignore[self.place(candidate)]
            if ".git" in relative.parts or any(candidate.is_relative_to(place) for place in self.excluded):
                return True
            for parent in reversed(relative.parents):
                if parent.parts and ignore.match_file(parent.as_posix() + "/"):
                    return True
            if relative.parts and ignore.match_file(relative.as_posix() + ("/" if path.is_dir() else "")):
                return True
        return False

    def require(self, path, origin, *, directory=False):
        path = Path(path)
        relative = self.relative(path)
        self.relative(path.resolve())
        if self.ignored(path):
            raise ValueError(f"{origin}: input {relative.as_posix()} is excluded by publishing rules")
        exists = path.is_dir() if directory else path.is_file()
        if not exists:
            raise ValueError(f"{origin}: missing {'directory' if directory else 'file'} {relative.as_posix()}")
        return path.resolve()

    def files(self, directory):
        for current, folders, files in os.walk(directory):
            here = Path(current)
            folders[:] = sorted(
                name for name in folders
                if not (here / name).is_symlink() and not self.ignored(here / name)
            )
            for name in sorted(files):
                source = here / name
                if source.is_file() and not self.ignored(source):
                    yield source

    def parts(self, parts):
        if not isinstance(parts, list):
            raise ValueError("manifest requires an ordered parts list")
        for spec in parts:
            if not isinstance(spec, dict) or not isinstance(spec.get("id"), str):
                raise ValueError("each part requires a string ID")
            pid = spec["id"]
            if spec.get("type") != "folder":
                if spec.get("type") in {"md", "html"}:
                    self.require(self.base / spec["src"], pid)
                yield spec
                continue
            directory = self.require(self.base / spec["src"], pid, directory=True)
            for path in sorted(self.files(directory), key=lambda file: file.relative_to(directory).as_posix()):
                suffix = path.suffix.lower()
                if suffix not in {".md", ".html"}:
                    continue
                slug = re.sub(r"[^a-z0-9]+", "-", path.relative_to(directory).as_posix().lower()).strip("-")
                yield {**spec, "id": f"{pid}-{slug}", "type": suffix[1:],
                       "src": os.path.relpath(path, self.base)}

    def mirror(self, source, destination, origin, *, directory=False):
        """Copy only the declared input and retain project-relative layout."""
        source = Path(source)
        relative = self.relative(source)
        self.require(source, origin, directory=directory)
        target = destination / relative
        if directory:
            target.mkdir(parents=True, exist_ok=True)
            for file in self.files(source):
                copy = destination / self.relative(file)
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, copy)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        return target
