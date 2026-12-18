# Annotato shape sources

This directory is the authoritative, build-time annotation library. It is separate from `icons-source/` (toolbar icons) and from `app/icons/` (GTK symbolic icon assets). The initial 18 files are the application's existing original vector designs migrated to SVG, not replacements downloaded from Lucide. Original artwork is MIT-licensed (see the root LICENSE). Lucide-derived additions retain the upstream notices in the root LUCIDE-LICENSE; check the license of each new source.

## Adding a shape

1. Download an original, stroked SVG from https://lucide.dev/icons/ (not the GTK filled-symbolic version).
2. Save it here using its lowercase kebab-case name, e.g. `thumbs-up.svg`. The display name is `Thumbs Up`.
3. Run `python3 tools/generate_shapes.py --report dist/shape-report.json` from the repository root. This validates and compiles the entire library. Read its warnings and optionally run `python3 tools/preview_shapes.py --output dist` with Python Cairo installed to view all three styles.
4. Commit the SVG and any optional adjacent override; do not commit the generated Python registry or dist outputs. Tag a release normally. The release workflow generates shapes before running the tests and attaches a classification report and paginated preview images to the release.

No registration list, Python changes, network access during generation, or runtime SVG parser is needed. Shapes are discovered non-recursively, sorted by filename, and displayed alphabetically; a large picker is paginated in groups of 25. All names must be distinct. The installed application cannot discover new SVG files until rebuilt/reinstalled.

## Supported SVG subset

The compiler accepts the standard stroke-only Lucide format: a positive four-number `viewBox` (usually `0 0 24 24`), inherited `fill="none"` and a visible stroke, paths with `M L H V C S Q T A Z` (absolute and relative, repeated parameters, compact arc flags), circles, ellipses, rectangles (including rounded corners), lines, polylines, polygons, and simple untransformed groups. It normalizes geometry into a square, preserving the source aspect ratio; the app can then resize annotations freely. Curves remain cubic Bezier paths at runtime. Elliptical arcs are converted to cubic approximations. Original stroke color/width are intentionally replaced by the user's active settings. Round joins/caps match Lucide. This is not a general SVG renderer: transforms, external references, CSS/style attributes, scripts, images, text, masks, clipping, gradients, filled source artwork, nested viewports and unsupported elements or attributes fail with the source filename rather than being silently discarded. Use the unmodified outline icon or simplify such SVGs first. The compiler is intended for trusted, version-controlled artwork and limits input size and geometric complexity.

## How fill detection works

- `Z`/`z`, paths whose endpoints agree within a small normalized tolerance, and explicitly closed primitives are contour candidates. Open paths can form a contour only if their endpoints connect in an unbranched cycle; gaps are not bridged and branches are not guessed.
- Candidate curves are flattened for topology analysis only. Self-intersecting, degenerate, touching/intersecting, and ambiguous branched contours are conservatively downgraded to outline-only with a warning. Curve analysis is approximate, not a proof of exact topology.
- The top-level, nonoverlapping contours become fill regions. Nested contours default to details, never automatic holes. A warning identifies nested geometry so a reviewer can specify intended holes.
- Non-boundary strokes are always drawn. With an opaque Filled style, their portions inside the fill are redrawn with black or white for contrast; outside strokes retain the selected color. Translucent uses a 25% interior fill before the overall annotation opacity. Outline has no fill. Shape opacity is composited once across the complete annotation, including details, to avoid overlapping semi-transparent strokes becoming unexpectedly darker.
- If no safe fill exists, Filled and Translucent are disabled when editing that shape; the renderer also falls back to Outline for stale styles. The global preferred style is preserved for other shapes. Existing Check, Cross and Question are intentionally outline-only.

## Optional per-shape overrides

A sibling `NAME.fill.json` can override the automatic decision. Subpath indices are **zero-based in SVG document order**, including each drawable subpath within a compound path. Move-only paths are ignored. `shape-report.json` lists indices, closure, and normalized bounds, along with inferred contours, fill/detail/cutout indices and warnings. Recheck the indices if the source SVG changes.

For a donut with outer circle at index 0 and inner circle at index 1:

```json
{
  "fill": [0],
  "cutouts": [1]
}
```

For a face with outer circle at index 0 and three detail subpaths:

```json
{
  "fill": [0],
  "details": [1, 2, 3]
}
```

`fill` lists closed exterior subpaths; `cutouts` lists closed interior subpaths. Exterior contours must be nonintersecting and non-nested. Each cutout must lie strictly inside one exterior and cannot intersect or nest within another cutout. The runtime uses the even-odd fill rule. When omitted, `details` defaults to all stroke subpaths not listed as fill or cutouts; an empty list explicitly disables contrast recoloring. Details never remove the original visible strokes. Use `{"fill": []}` for intentionally outline-only geometry.

When the visible perimeter consists of open or complicated strokes, supply a separate, closed fill contour using coordinates in the source viewBox. For example:

```json
{
  "fill_path": "M 2 2 H 22 V 22 H 2 Z",
  "details": [1, 2]
}
```

`fill_path` can be one SVG path-data string or an array of strings, and can optionally coexist with `fill` indices if the resulting regions are disjoint. It does not draw a new visible outline. Only explicitly closed contours or contours returning to their start are accepted. This lets you keep the original stroke artwork while prescribing a deliberate fill boundary. The build rejects invalid indices, ambiguous/invalid explicit fill geometry, unknown override keys and orphan override files. Automatic ambiguous contours warn and stay stroke-only; bad manual overrides fail the build.
