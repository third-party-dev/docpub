"""Publish an outer project's documentation to independent artifact paths."""

import argparse
import os
import time
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

import yaml

from . import assemble, plain, render_astro, render_epub, render_info, render_llms, render_man, render_pdf, render_web, split_listings
from .output import publish
from .project import Project
from .revision import describe

RESOURCES = Path(__file__).resolve().parent
CHECKOUT = RESOURCES.parent.parent if RESOURCES.parent.name == "src" else RESOURCES
RENDERERS = {
    "web": render_web, "astro": render_astro, "pdf": render_pdf,
    "epub": render_epub, "man": render_man, "info": render_info, "llms": render_llms,
}


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "destination"):
        command = commands.add_parser(name)
        command.add_argument("--project-root", default=".")
        command.add_argument("--manifest", default="manifest.yml")
        command.add_argument("--manual", action="append", default=[], metavar="NAME=DIR",
                             help="Where a manual from another repository is; manifests take it in as {manual: NAME}, "
                                  "and --manifest NAME builds it alone")
        command.add_argument("--out")
        if name == "build":
            command.add_argument("--build", help="Parent directory for per-run scratch space")
            command.add_argument("--targets", default="pdf,epub,web")
            command.add_argument("--astro-prefix", default="manual")
            command.add_argument("--astro-base", default="/")
            command.add_argument("--astro-trailing-slash", choices=("never", "always"), default="never")
    return parser


def manuals_of(args):
    found = {}
    for manual in args.manual:
        name, _, where = manual.partition("=")
        if not name or not where or not Path(where, "manifest.yml").is_file():
            raise ValueError(f"--manual {manual!r}: expected NAME=DIR, with a manifest.yml in DIR")
        found[name] = Path(where).resolve()
    return found


def paths(args, manuals):
    root = Path(args.project_root).resolve(strict=True)
    alone = args.manifest in manuals
    manifest_path = (manuals[args.manifest] / "manifest.yml" if alone else root / args.manifest).resolve(strict=True)
    if not alone and not manifest_path.is_relative_to(root):
        raise ValueError("the manifest must be within the project root")
    manifest = assemble.load_manifest(manifest_path)
    if not isinstance(manifest, dict):
        raise ValueError("manifest must contain a mapping")
    manifest = assemble.take_in_manuals(manifest, manuals)
    configured = Path(manifest.get("output", "outputs/docpub"))
    if configured.is_absolute() or ".." in configured.parts:
        raise ValueError("manifest output must be within the project root; use --out for an external path")
    output = (root / (args.out if args.out is not None else configured)).resolve()
    if args.out is None and not output.is_relative_to(root):
        raise ValueError("manifest output resolves outside the project; use --out for an external path")
    if root.is_relative_to(output) or manifest_path.is_relative_to(output):
        raise ValueError("output cannot contain the project root or manifest")
    if output.is_relative_to(CHECKOUT) or CHECKOUT.is_relative_to(output):
        raise ValueError("output overlaps the publisher checkout")
    return root, manifest_path, manifest, output


def build(args, manuals, root, manifest_path, manifest, output):
    targets = list(dict.fromkeys(name.strip() for name in args.targets.split(",") if name.strip()))
    if not targets or set(targets) - RENDERERS.keys():
        raise ValueError(f"invalid targets: {args.targets}")
    scratch = (root / args.build).resolve() if args.build else None
    if scratch:
        if scratch.is_relative_to(output) or output.is_relative_to(scratch) or manifest_path.is_relative_to(scratch):
            raise ValueError("scratch space must be separate from the manifest and output")
        if scratch.is_relative_to(CHECKOUT) or CHECKOUT.is_relative_to(scratch):
            raise ValueError("scratch space overlaps the publisher checkout")
        scratch.mkdir(parents=True, exist_ok=True)
    context = nullcontext(mkdtemp(prefix="docpub-", dir=scratch)) if scratch else TemporaryDirectory(prefix="docpub-")
    with context as folder:
        if scratch:
            print(f"Build workspace: {folder}")
        work = Path(folder)
        project = Project(root, manifest_path, output, scratch or work, manuals)
        manifest["parts"] = list(project.parts(manifest.get("parts")))
        prepared = assemble.prepare(manifest, project.base, project=project, workspace=work / "inputs")
        inputs = {spec["id"]: (project.base / spec["src"]).resolve() for spec in manifest["parts"] if spec.get("type") in {"md", "html"}}
        manifest["revision"] = describe(manifest_path, inputs.values())
        # The day of the build; SOURCE_DATE_EPOCH makes it repeatable.
        manifest["date"] = time.strftime("%Y-%m-%d", time.gmtime(float(os.environ.get("SOURCE_DATE_EPOCH") or time.time())))

        def source(part):
            if part.id not in inputs:
                return None
            path = inputs[part.id]
            name = next((name + "/" for name, folder in manuals.items() if path.is_relative_to(folder)), "")
            return name + project.relative(path).as_posix()
        staged = {}
        for target in targets:
            assemble.ERRORS.clear()
            stage = work / "artifacts" / target
            stage.mkdir(parents=True)
            staged[target] = stage
            entries = plain.output_entries(manifest, target) if target in {"man", "info"} else (None,)
            for entry in entries:
                selection = plain.selection(manifest, target, entry) if entry is not None else None
                split = split_listings.split if target in {"web", "astro"} else None
                book = assemble.assemble(manifest, target, project.base, work, prepared=prepared,
                                         select=selection, split=split, project=project)
                if assemble.ERRORS:
                    raise ValueError(f"{len(assemble.ERRORS)} problem(s) while assembling {target}")
                render = RENDERERS[target].render
                if target == "astro":
                    routes = render_astro.Routes(args.astro_prefix, args.astro_base,
                                                 [part.spec for part in book.parts], args.astro_trailing_slash)
                    render(book, RESOURCES, stage, routes)
                elif target == "llms":
                    render(book, stage, source=source, revision=manifest["revision"])
                elif entry is not None:
                    render(book, stage, entry)
                else:
                    render(book, RESOURCES, str(work), stage)
                if assemble.ERRORS:
                    raise ValueError(f"{len(assemble.ERRORS)} problem(s) while rendering {target}")
        publish(output, staged)
    print(f"Published {', '.join(targets)} to {output}")


def main():
    parser = arguments()
    args = parser.parse_args()
    try:
        manuals = manuals_of(args)
        project = paths(args, manuals)
        if args.command == "destination":
            print(project[-1])
        else:
            build(args, manuals, *project)
    except (ValueError, OSError, TypeError, KeyError, RuntimeError, ImportError, yaml.YAMLError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
