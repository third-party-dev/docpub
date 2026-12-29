# Docpub

Docpub assembles a project's Markdown, HTML, generated source listings and API reference into static web, Astro/Starlight export, PDF, EPUB, man, GNU Info or one Markdown file for language models. A project owns its manifest, authored content and output location. Docpub ships its own renderers, generators, templates and default theme.

## Try the example

[Field Notes](examples/field-notes/README.md) is a complete sample project with Markdown and HTML chapters, local images, a generated API reference, and a source listing.

## Publish a project

Keep `.publishignore` at the project root. The manifest can live in the root or in a directory such as `docs/`.

```text
project/
  .publishignore
  docs/
    manifest.yml
    guide/
      10-overview.md
    reference/
      options.html
  outputs/
```

```yaml
title: Project Manual
output: outputs/docpub
parts:
  - {id: guide, type: folder, src: guide}
  - {id: options, type: html, src: reference/options.html}
```

Docpub is a tool of the environment: a project calls `docpub`, and whoever calls the project sees to it that `docpub` is there and works. There are two ways, with the same command and the same options:

- **The wrapper `bin/docpub`** runs in a container and needs only Docker or Podman. `./do install` in the checkout links it into `~/.local/bin` (`./do install DIR` elsewhere). The program finds its checkout through the link.
- **The Python package**, for an environment that has what docpub needs, such as one made from the [Dockerfile](Dockerfile): `pip install` it from the checkout.

```sh
docpub build --project-root /path/to/project --manifest docs/manifest.yml --targets web,epub
docpub --engine podman build --project-root /path/to/project --manifest docs/manifest.yml \
  --targets astro --out /path/to/site/dist/imports
```

The wrapper needs a POSIX shell, GNU `realpath`, and a usable local Docker or Podman installation. It makes an image with what Docpub needs the first time, and runs this checkout in it: a change of Docpub needs no new image. The image is kept as an archive in a cache, so that later work, and another computer that gets the archive, needs no network: `$DOCPUB_CACHE`, else `$YANNT_CACHE`, else the cache of the yannt workspace around this checkout, else `~/.cache/docpub`. `docpub image` only gets the image; `DOCPUB_REBUILD=1` makes it again. Explicit `--engine docker` or `--engine podman` selects that engine. With no selection, it tries usable Docker first and then usable Podman. Input is mounted read-only, with separate writable artifact and optional scratch mounts. Podman uses the invoking user's ID mapping when run rootless. The image includes the renderer dependencies and fonts.

Run natively after installing the package from the checkout into your Python environment. Only `--engine` and the command `image` belong to the wrapper alone.

```sh
python -m pip install /path/to/docpub
docpub build --project-root /path/to/project --manifest docs/manifest.yml --targets web,epub
```

Native operation uses the Python environment and PATH you provide. The tool runs without Docker or Podman. The checkout is the distribution source.

### Native dependencies

| Use | Dependencies |
| --- | --- |
| Core publisher | Python 3.10+, which Griffe needs (in the image, as usual, it doesn't matter which Python you have), Griffe 1.15, Jinja2, lxml, markdown-it-py, mdit-py-plugins, pathspec, Pygments, PyYAML and tinycss2. The Python package metadata declares these. |
| PDF | The `pdf` extra supplies WeasyPrint. Its platform dependencies include Pango, HarfBuzz and fontconfig, with appropriate fonts. The container has DejaVu, Liberation, Vollkorn, STIX, Inter and JetBrains Mono. |
| GNU Global listing resolver | `gtags` and `global` on PATH. Python listings can use the built-in Python resolver. |
| man and Info | `mandoc` and `makeinfo`, respectively, on PATH. Use a complete Texinfo installation with its Perl dependencies. |
| Astro export | Core publisher. Building the exported content into a site uses the receiving site's Astro/Starlight toolchain. See [Astro export](ASTRO.md). |
| Maintainer verification | Git for source-discovery parity, pypdf for structural PDF checks, and EPUBCheck for EPUB validation. |

### Paths, filtering and output

- `--project-root` sets the consuming project. `--manifest` and relative `--out` paths use that root. An explicit `--out` may point to another checkout. Manifest `output` must stay inside the project, defaults to `outputs/docpub`, and can be overridden with `--out`.
- Part sources, API roots, attachments, custom themes and generator inputs use paths relative to the manifest directory. Local assets resolve from the file that refers to them first, with manifest-directory and manifest `assets/` fallbacks. Site routes in anchor links may be root-relative. Folder parts recursively expand Markdown and HTML in lexical path order. Their IDs include the folder part ID and the slug of the relative filename, including its extension, for example `guide-10-overview-md`. Use explicit part entries for custom order or IDs.
- Project-root `.publishignore` uses gitignore-style patterns relative to the project root. It applies to explicit and discovered content, including local assets, themes, source listings, API extraction and generator inputs. Ignored discoveries are omitted, and an ignored required reference stops the build with a diagnostic. Listing-specific rules can narrow the selection further. Links through symlinks cannot bypass the project filter. Folder discovery skips directory symlinks. Output and scratch are excluded from content discovery.
- Requested outputs are rendered in a private per-run workspace before publication. The destination keeps ownership metadata in `.docpub-outputs.json`. Rebuilds replace files owned by each selected target and remove that target's stale files. Unrelated files are preserved, and an existing unowned file at an artifact path is an error. Failed renders leave prior artifacts intact. A destination lock serializes publication. When `--build DIR` is set, the per-run workspace is retained under that directory for debugging.
- The default targets are PDF, EPUB and web. `llms` makes one Markdown file, see below. Select `man` or `info` when the manifest declares the corresponding output entries. The [sample fixture](tests/fixtures/project/docs/manifest.yml) configures all targets.

### Generated content

Use `type: generated` with `generator: listing` and the source directory as the first argument. See [source listings](SOURCE-LISTINGS.md) for highlighting and resolver options. `type: api` supports the static Python provider and versioned JSON provider. The test fixture shows how an API record links to an authored tutorial and source listing. See [API and POSIX entries](MANIFEST.md) for provider records, attachments, and man and Info selectors.

A custom generator is a trusted project Python script. Declare its file and directory inputs in `inputs`. Docpub supplies a filtered workspace, retaining the paths relative to the manifest directory, and the existing `--root`, `--out` and `--symbols` arguments. Use the filtered paths for all declared inputs. This is a publishing filter and does not sandbox a project script. Run authored HTML and scripts only from projects you trust.

## Mark up code, dumps and boxes

Markdown code fences get classes for the theme to style. `console` marks prompts and
commands, and languages known to Pygments get token classes with the prefix `t-`.
`hexdump` takes the output of `xxd -g1` and marks byte ranges in both columns, with
a key below. Ranges are decimal or `0x` hex, include both ends, and `_` in a label is a space:

````markdown
```hexdump 0-7=length 8-64=text
00000000: 40 00 00 00 00 00 00 00 7b 22 77 22 3a 7b 22 64  @.......{"w":{"d
```
````

A block quote that begins with `**The question.**`, `**Rule.**` (or `**Rule 3.**`),
`**Aside.**` or `**Story.**` gets the class `box` and one of `box-question`, `box-rule`,
`box-aside` and `box-story`.

`theme` in the manifest styles every target. Put `@page` rules and other print styling in a file
of its own and name it in `print_theme`: EPUB checkers reject them. Both paths are relative to the manifest.

## The sidebar of the web pages

The sidebar folds: a part, its chapters, their sections. At first only the current part and chapter are open. Two buttons fold and unfold all of it, and what the reader
opened stays so from page to page, as does the position. A page whose title is `<h1 class="part-opener">` begins a part, and the pages up to the next one belong to it. A
manifest without such pages has its chapters at the top level.

## Numbers for parts and chapters

`number_parts: true` in the manifest counts the pages that begin a part: 1, 2, 3. The chapters of a part have its number in front, 1.1, 1.2, and begin again at 1 in the next. The contents
and the bookmarks of the PDF then have the chapters below their part. A page with `numbered: false` has no number, as usual, but a numbered page has to be in a numbered part.
How many levels of headings in a chapter get a number is still what `number_depth` says.

## The date and the revision

The footer of the web pages, the title page of the PDF and the one of the EPUB say on which day the book was built, and from which commit of each repository that has chapters
of it: "with changes" if one of these chapters wasn't committed. The day comes from `SOURCE_DATE_EPOCH` if that's set. A folder that isn't in a Git repository has no revision.

## One Markdown file for language models

`--targets llms` writes the whole book into `llms-full.txt`. It works with any manifest. Links between chapters lead to headings in the same file, and a line `Source:` under the
heading of each page names the file it was made from. A picture becomes its alternative text and caption, and the marked bytes of a dump are listed below it. The same input gives
the same bytes, so there's a revision in it and no date. Two options in the manifest:

```yaml
llms:
  out: manual.md              # default: llms-full.txt
  exclude_parts: [listing]    # links to them become plain text
```

## Share chapters between books

`other_books: [other.yml]` in a manifest lists manifests that use some of the same
chapters. A link to a chapter that only another book has becomes its text and the title of that
book. Without `other_books` such a link stops the build.

## Take in a manual from another repository

A manual that lives elsewhere is a folder with a `manifest.yml` and the chapters it names. One option says where it is,
relative to your current directory. The folder is mounted read-only:

```sh
docpub build --manual unipath=/path/to/unipath/docs/manual --manifest docs/bible.yml --targets pdf
docpub build --manual unipath=/path/to/unipath/docs/manual --manifest unipath --targets pdf    # that manual alone
```

A manifest takes it in by name, whole or in pieces:

```yaml
parts:
  - {manual: unipath, skip: [about], parts: [part-unipath, why]}
  - {id: part-developer, type: md, src: chapters/front/part-developer.md}
  - {manual: unipath, parts: [dev-design]}
```

Without `parts` an entry takes everything that isn't in `skip`. IDs get the name in front (`unipath-why`), so that two manuals can use the
same ones. Only `md` and `html` parts can be taken in. A part that no entry mentions stops the build, and so does a manifest that
needs a manual when there's no `--manual` for it. A manual that is built alone takes its
`theme` and `print_theme` from the project, as if its folder were in the project root. The `.publishignore` in the folder of a manual is for
that manual; the one of the project is not.

## Verify the publisher

`./run-tests.sh` runs the tests in the image. Or install `.[pdf,test]` from a checkout and the relevant native tools, then run:

```sh
python -m unittest discover -s tests -v
```

The test fixture is a small independent project. The checks inspect text, HTML and EPUB structure, local links, PDF bookmarks and annotations, POSIX output and asset bytes. No visual or multimodal tooling is required.
