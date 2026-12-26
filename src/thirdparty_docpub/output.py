"""Install staged artifacts without taking ownership of other output files."""

import fcntl
import json
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory


def owned_path(root, name):
    relative = Path(name)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError(f"invalid artifact path {name!r}")
    if relative.parts[0].startswith("."):
        raise ValueError(f"reserved artifact path {name!r}")
    path = root / relative
    if any(parent.is_symlink() for parent in (path, *path.parents) if parent != root and parent.is_relative_to(root)):
        raise ValueError(f"artifact path uses a symbolic link: {path}")
    return path


def write_atomic(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary = Path(temp.name)
        try:
            write(temp)
            temp.flush()
            os.chmod(temporary, 0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def publish(output, staged):
    output.mkdir(parents=True, exist_ok=True)
    lock = output / ".docpub.lock"
    state = output / ".docpub-outputs.json"
    if lock.is_symlink() or state.is_symlink():
        raise ValueError(f"symbolic link in publishing state: {output}")
    with lock.open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        previous = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
        current = dict(previous)
        files = {}
        stale = set()
        for target, directory in staged.items():
            paths = {path.relative_to(directory).as_posix(): path
                     for path in directory.rglob("*") if path.is_file()}
            for name, source in paths.items():
                path = owned_path(output, name)
                if name in files or any(name in entries for key, entries in previous.items() if key != target):
                    raise ValueError(f"multiple targets own artifact {name}")
                if path.exists() and (not path.is_file() or name not in previous.get(target, ())):
                    raise ValueError(f"refusing to overwrite an unowned path: {path}")
                if any(parent.is_file() for parent in path.parents if parent.is_relative_to(output)):
                    raise ValueError(f"artifact parent is a file: {path}")
                files[name] = source
            stale.update(set(previous.get(target, ())) - paths.keys())
            current[target] = sorted(paths)
        stale_paths = [owned_path(output, name) for name in sorted(stale)]
        if any(path.exists() and not path.is_file() for path in stale_paths):
            raise ValueError("a formerly owned artifact is no longer a regular file")
        replacements = {owned_path(output, name): source for name, source in sorted(files.items())}
        with TemporaryDirectory(dir=output, prefix=".docpub-rollback-") as directory:
            backups = {}
            for index, path in enumerate([*replacements, *stale_paths]):
                if path.exists():
                    backup = Path(directory) / str(index)
                    try:
                        os.link(path, backup)
                    except OSError:
                        shutil.copy2(path, backup)
                    backups[path] = backup
            changed = []
            try:
                for path, source in replacements.items():
                    def copy(temp):
                        with source.open("rb") as stream:
                            shutil.copyfileobj(stream, temp)
                    write_atomic(path, copy)
                    changed.append(path)
                for path in stale_paths:
                    if path.exists():
                        path.unlink()
                        changed.append(path)
                data = (json.dumps(current, indent=2, sort_keys=True) + "\n").encode()
                write_atomic(state, lambda temp: temp.write(data))
            except OSError:
                for path in reversed(changed):
                    if path in backups:
                        backups[path].replace(path)
                    else:
                        path.unlink(missing_ok=True)
                raise
