#!/bin/sh
# The tests, in the image. Arguments: modules (tests.test_api ...).
set -eu
cd "$(dirname "$0")"
if ! docker info >/dev/null 2>&1 && ! podman info >/dev/null 2>&1; then
    echo "SKIPPED: the tests of docpub need docker or podman, and neither can be used here"
    exit 0
fi
image=$(bin/docpub image)
[ "$#" -gt 0 ] || set -- discover -s tests
engine=${image%% *}
keep=
[ "$engine" != podman ] || keep=--userns=keep-id
# shellcheck disable=SC2086
exec "$engine" run --rm $keep --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/opt/docpub:ro" -w /opt/docpub \
    --entrypoint python3 "${image#* }" -m unittest "$@"
