# Field Notes example

The [manifest](manifest.yml) publishes a [Markdown walkthrough](content/guide/01-first-note.md),
an [HTML reference](content/reference.html), and API and source pages generated
from [the same Python module](src/field_notes.py). The two authored pages each
use a different local image from [content/assets](content/assets).
The [ignore file](.publishignore) excludes bytecode and scratch files.

From the Docpub checkout root, publish the example with Docker or Podman:

```sh
example_out=$(mktemp -d)
./bin/docpub build --project-root examples/field-notes \
  --targets web,epub --out "$example_out"
printf '%s\n' "$example_out/web/index.html"
```

For a native build, use `docpub-cli` in place of `./bin/docpub` with
the same arguments and the [documented native dependencies](../../README.md#native-dependencies).
The manifest also supports `astro`, `pdf`, `man`, and `info`.
Choose an output directory outside the Docpub checkout.
