# The recipes of docpub. It needs no build: bin/docpub makes its image the first time, or takes it from the cache.

default:
    @./do --list

test *modules:
    ./run-tests.sh {{modules}}

# Links the program into DIR, so that it's in the PATH and other projects find it.
install dir="~/.local/bin":
    mkdir -p {{dir}} && ln -sfn "$PWD/bin/docpub" {{dir}}/docpub && ls -l {{dir}}/docpub

# Gets the image, for later work without a network.
image:
    bin/docpub image

# The version in every file that has it (tools/versions.txt): major, minor, patch or a version, with --dry-run to only look.
bump-version *args:
    @python3 tools/bump_version.py {{args}}

# The wheel and the source distribution, in dist/ (or DIST).
package:
    ./tools/package.sh
