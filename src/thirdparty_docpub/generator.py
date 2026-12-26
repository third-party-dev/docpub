"""Build command lines for built-in and trusted project generators."""

import os
import sys


def command(spec, project, workspace):
    name = spec["generator"]
    args = [str(arg) for arg in spec.get("args", [])]
    for arg in args:
        if arg.split("=", 1)[0] in {"--root", "--out", "--symbols", "--scope"}:
            raise ValueError(f"[{spec['id']}] generator arguments cannot override publisher paths")
    context = workspace / project.relative(project.base)
    context.mkdir(parents=True, exist_ok=True)
    origin = f"[{spec['id']}] generator"
    if name in {"listing", "generators/listing.py", "../generators/listing.py"}:
        if not args or args[0].startswith("-"):
            raise ValueError(f"{origin}: listing requires a source directory as its first argument")
        source = project.base / args[0]
        staged = project.mirror(source, workspace, origin, directory=True)
        args[0] = os.path.relpath(staged, context)
        path_options = {"--config": (project.base, context), "--references": (project.base, context),
                        "--notice": (source, staged), "--ignore-file": (source, staged)}
        for index, arg in enumerate(args[1:], start=1):
            option, equal, inline = arg.partition("=")
            if option not in path_options:
                continue
            if not equal and index + 1 == len(args):
                raise ValueError(f"{origin}: {option} requires a file")
            value = inline if equal else args[index + 1]
            base, copy_base = path_options[option]
            copy = project.mirror(base / value, workspace, origin)
            relative = os.path.relpath(copy, copy_base)
            if equal:
                args[index] = option + "=" + relative
            else:
                args[index + 1] = relative
        args.extend(("--scope", spec["id"]))
        return [sys.executable, "-m", "thirdparty_docpub.listing"], context, args

    inputs = spec.get("inputs")
    if not isinstance(inputs, list) or any(not isinstance(item, str) for item in inputs):
        raise ValueError(f"{origin}: a project script requires an inputs list")
    script = project.mirror(project.base / name, workspace, origin)
    for item in inputs:
        source = project.base / item
        project.mirror(source, workspace, origin, directory=source.is_dir())
    return [sys.executable, str(script)], context, args
