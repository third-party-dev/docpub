"""From which commits a book was made: "9daea66bcdef with changes, pparse 8ad14c7af028"."""

import subprocess
from pathlib import Path


def git(repository, *args):
    try:
        r = subprocess.run(["git", "-c", "safe.directory=*", "--no-optional-locks", "-C", str(repository), *args],
                           capture_output=True, text=True)
    except OSError:
        return None
    return r.stdout if r.returncode == 0 else None


def repository(path):
    return next((folder for folder in path.parents if (folder / ".git").exists()), None)


def describe(manifest, files):
    """The commit of each repository that has one of the files, the one of the manifest first and without a name; None if there is none."""
    found = {}
    for file in [manifest, *files]:
        if root := repository(Path(file)):
            found.setdefault(root, []).append(str(file))
    texts = []
    for root, own in found.items():
        commit = git(root, "rev-parse", "--short=12", "HEAD")
        if not commit:
            continue
        changed = git(root, "status", "--porcelain", "--", *own)
        name = "" if root == repository(Path(manifest)) else root.name + " "
        texts.append(name + commit.strip() + (" with changes" if changed else ""))
    return ", ".join(texts) or None
