# Overrides

This directory holds optional full-file overlays for Docker builds.
For ordinary development, edit the maintained file in `source 7.6/` or
`data/` directly. First check whether Docker already overlays that path.

| Overlay path | File replaced during the build |
| --- | --- |
| `overrides/source/<path>` | `source 7.6/<path>` |
| `overrides/data/<path>` | `data/<path>` |

When an overlay exists, make the change in the overlay. For example, Docker
ships `overrides/data/items/items.otb`. Editing only `data/items/items.otb`
would leave the image with the old item definitions.

Run `./overrides/diff.sh` from the repository root to compare overlay files
with their counterparts. Use `git diff` for edits to the maintained trees.
The Docker build logs one line per overlay and then compiles the merged tree.
A build outside Docker must apply any required overlays itself.

To try a local full-file replacement, place it at the matching overlay path
and rebuild the image. Removing that overlay and rebuilding restores the base
file. Add new C++ compilation units to the effective `Makefile.am`.
