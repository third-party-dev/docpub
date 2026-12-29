#!/bin/sh
# tools/package.sh: the wheel and the source distribution of docpub, in dist/ (or in DIST).
set -eu
cd "$(dirname "$0")/.."
DIST=${DIST:-$PWD/dist}
mkdir -p "$DIST"
DIST=$(cd "$DIST" && pwd)
version=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -n 1)
# From a copy, as setuptools leaves its folders where it builds.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git ls-files -co --exclude-standard | tar -cf - -T - | tar -xf - -C "$work"
python3 -m pip wheel --quiet --no-deps --no-build-isolation --wheel-dir "$DIST" "$work"
(cd "$work" && python3 -c 'import sys; from setuptools import build_meta; build_meta.build_sdist(sys.argv[1])' "$DIST" >/dev/null)
ls "$DIST"/thirdparty_docpub-"$version"*
