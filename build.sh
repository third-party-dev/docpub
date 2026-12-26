#!/usr/bin/env bash
# Usage: ./build.sh [--targets pdf,epub,web,astro,man,info] [--manifest manifest.yml] [--manual NAME=DIR]
# --manual says where a manual from another repository is (relative to where you are). Manifests take it in by NAME, and
# --manifest NAME builds it alone.
set -e
from=$PWD
cd "$(dirname "$0")"
if [ "$#" -eq 0 ]; then
  set -- --targets web,astro,pdf,epub --astro-prefix docs/name-of-manual
fi
args=() mounts=()
while [ "$#" -gt 0 ]; do
  case $1 in
    --manual=*) manual=${1#--manual=}; shift ;;
    --manual) manual=${2:-}; shift "$(($# > 1 ? 2 : 1))" ;;
    *) args+=("$1"); shift; continue ;;
  esac
  name=${manual%%=*}
  dir=$(cd "$from" && realpath -e -- "${manual#*=}") || dir=
  if [ "$name" = "$manual" ] || [ -z "$name" ] || [ ! -f "$dir/manifest.yml" ]; then
    echo "ERROR: --manual '$manual': expected NAME=DIR, with a manifest.yml in DIR" >&2
    exit 1
  fi
  mounts+=(-v "$dir:/manuals/$name:ro")
  args+=(--manual "$name=/manuals/$name")
done
docker build -q -t docpipe -f Dockerfile . >/dev/null
mkdir -p build out
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  -v "$(realpath ../../)":/work \
  "${mounts[@]}" \
  --entrypoint python3 \
  docpipe \
  "/work/docs/pipeline/engine/build.py" \
    --root /work/docs/pipeline \
    "${args[@]}"
