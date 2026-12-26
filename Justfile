# The recipes of docpub. It needs no build: bin/docpub makes its image the first time, or takes it from the cache.

default:
    @../../do --list

test *modules:
    ./run-tests.sh {{modules}}

# Gets the image, for later work without a network.
image:
    bin/docpub image
