# Annotato

Native Python/GTK4/Libadwaita/Cairo clipboard-first screenshot annotation and image markup editor. Targets Ubuntu 24.04 and 26.04 and Fedora Workstation 44 and 45, with Wayland and X11 clipboard helpers. No runtime network access or application-managed image history.

## Install or upgrade

Download the `.deb` from [GitHub Releases](https://github.com/trentboeschen/annotato/releases) and install it:

```sh
sudo apt install ./annotato_1.1.5_all.deb
```

On Fedora Workstation 44 or 45, download the `annotato-<version>-1.noarch.rpm` and `SHA256SUMS` from the same GitHub Release. For example (substitute the current version):

```sh
sha256sum --ignore-missing -c SHA256SUMS
sudo dnf install ./annotato-1.1.5-1.noarch.rpm
```

The RPM is unsigned. DNF normally permits unsigned local files; if your local-package signature policy rejects it, and you have independently verified and trust the release, use the per-command override `sudo dnf --setopt=localpkg_gpgcheck=0 install ./annotato-1.1.5-1.noarch.rpm`. This leaves repository signature checks enabled and does not alter system settings. A release checksum detects corruption but is not a signature.

Search for Annotato, screenshot, markup, annotation, image editor or clipboard in GNOME's application list. Pin Annotato to the dock using its context menu. To launch from a terminal, run `annotato`.

Under Settings > Keyboard > View and Customize Shortcuts > Custom Shortcuts, add `annotato` with your preferred shortcut (e.g. Super+Shift+A). The installer does not change shortcut assignments or file defaults. Annotato's sole supported command is `annotato`; update any older shortcuts to this command.

## Open image files

Annotato registers PNG, JPEG, GIF, BMP, TIFF, WebP, SVG, ICO and several portable bitmap formats with the desktop. Right-click a file in Files (Nautilus) and select Open With > Annotato, or use:

```sh
annotato /path/to/image.png
annotato first.png second.jpg
```

A file launch opens the requested file (one editor window per image) instead of importing the clipboard. File import decodes to a raster image; animated GIF/WebP and multipage TIFF are not animation or page editors (only a decoded still image is used), and SVG is rasterized. PNG is the output format. An unreadable image produces an error rather than substituting clipboard contents. Annotato does not replace the default viewer.

## Use

Copy a screenshot using your normal capture tool. Launch Annotato; it requests the clipboard image automatically after the editor first receives keyboard focus, retrying up to six times at 200 ms intervals after failures while the editor is focused and still empty. On success, exhaustion, focus loss after initial activation, manual paste, file opening, or close, automatic import stops. If no image is available, use the Paste or Open icons or drag a local image file onto the window.

The interface uses locally bundled Lucide/Feather-derived GTK symbolic icons, with hover tooltips and accessibility labels. The wide toolbar collapses into a hamburger popover at approximately 980 text-scaled logical pixels, without horizontal scrolling. Selection-edit controls appear only when an annotation is selected; Edit Text appears only for a text selection. The palette icon shows the current annotation color. The Shape button shows the current shape and has a dropdown to choose another shape. The picker uses a five-column grid, paginated at 25 shapes per page.

Draw pen strokes, highlights, arrows, lines, rectangles, ellipses, text or shapes. Click to stamp a shape or drag to size. Use the palette menu for preset and custom colors. Use the sliders menu for width, opacity, text size and fill. Outline, Filled and Translucent are offered for shapes with supported closed fill geometry; outline-only shapes disable the other two fill modes. The fill choice for other shapes is retained. Select an annotation to move, resize, rotate, edit text, change styling or delete. Selection uses bounding boxes.

Crop by dragging the region to keep; Redact creates an opaque black region in the flattened output (review before sharing). Undo/redo supports 40 operations. Fit returns to fit-to-window; zoom is centered and does not include panning.

- Ctrl+V: paste (replaces current image and annotations)
- Ctrl+C: copy flattened image, keep editor open
- Ctrl+Enter: copy flattened image and close
- Ctrl+O / Ctrl+S: open / save PNG
- Ctrl+Z / Ctrl+Shift+Z or Ctrl+Y: undo / redo
- Delete: delete selected annotation

Copy & Close hands PNG bytes to `wl-copy` on Wayland or `xclip` on X11. These utilities may stay alive as clipboard owners until replaced; this is not a permanent application service. If the helper fails, the editor stays open and attempts normal GTK clipboard copy. Clipboard managers, including Copyous, remain independent; their retention policies still apply. Opening/pasting a new image replaces the current work; closing discards unsaved work. No image files are written unless Save PNG is used.

Settings (tool, color, width, opacity, shape, text size, window size) are stored in `~/.config/annotato/settings.json`. No position restoration is attempted on Wayland.

## Add annotation shapes

The `shapes-source/` folder is the authoritative library. Drop a standard stroked SVG from [Lucide](https://lucide.dev/icons/) into this folder with a lowercase kebab-case filename (e.g. `thumbs-up.svg`). No registration list or Python editing is required. The compiler generates the normalized Cairo instructions during the build. The original 18 shapes have been migrated to SVG and retained. Additional SVGs are discovered automatically, and the picker is alphabetical.

Automatic fill classification is conservative. Top-level closed contours fill, open strokes remain strokes, and nested contours default to details. Optional adjacent `NAME.fill.json` overrides specify intentional holes, stroke-only shapes or custom closed fill geometry. The compiler rejects unsupported SVG features and invalid overrides. See [the shape source documentation](shapes-source/README.md) for the complete SVG subset, override format and validation examples.

## Build locally

The root `VERSION` file is the source of truth for the package version. The Debian package build requires Python 3 (standard library only for shape generation), `dpkg-deb` and standard shell utilities. `build.sh` regenerates the shapes before packaging them, without downloading any dependencies. The generated registry is ignored in Git.

```sh
sh build.sh dist
```

To build an RPM locally on Fedora 44 or 45:

```sh
sudo dnf install rpm-build redhat-rpm-config tar gzip python3 python3-cairo python3-cairosvg python3-pillow desktop-file-utils
sh build-rpm.sh dist
```

The RPM builder stages the working tree in a temporary directory, regenerates the shape library, runs all tests and packages the same launcher, desktop entry, application icon and image associations as the Debian build. The resulting `dist/annotato-<version>-1.noarch.rpm` contains Python source, not interpreter-version-specific bytecode. The RPM spec declares Fedora-native runtime dependencies. No elevated privileges are needed to run either build script after installing dependencies.

For Ubuntu source-level development, install the runtime dependencies listed in `build.sh` and the test dependencies:

```sh
sudo apt install python3-cairo python3-cairosvg python3-pil desktop-file-utils
/usr/bin/python3 tools/generate_shapes.py --report dist/shape-report.json
/usr/bin/python3 -m unittest discover -s tests -v
/usr/bin/python3 tools/preview_shapes.py --output dist
/usr/bin/python3 app/main.py
```

The preview tool generates `dist/shape-preview-01.png` and subsequent pages as needed. The generator writes `app/generated_shapes.py`, which is imported by the runtime; there is no XML parsing dependency in the installed package. A source archive can include a generated snapshot for immediate source launches; it will be regenerated on every package build.

Toolbar icon sources are separate (`icons-source/`). Regenerate their GTK-compatible outline geometry only when changing toolbar icons, using `python3 tools/generate-symbolic-icons.py` with Inkscape installed. Those generated toolbar icon assets are committed. CairoSVG and Pillow are test dependencies, not runtime dependencies. The runtime package dependencies are unchanged by the SVG shape compiler. Application source and original artwork: MIT; see also `LUCIDE-LICENSE` for the adapted icon assets and Lucide-derived shape additions.

## Release using GitHub Actions

Update `VERSION`, commit all source and test changes, and push/merge into `main` before tagging that commit. For example:

```sh
git tag -a v1.1.5 -m 'Annotato v1.1.5'
git push origin v1.1.5
```

The tag-triggered workflow checks that the tag matches `VERSION`, installs test dependencies, generates the library and JSON classification report, tests the app, renders preview sheets, builds and validates the package, and creates a GitHub Release or uploads to the corresponding existing release. It also builds an architecture-independent RPM in a Fedora 44 container, runs the tests there, and checks that the same RPM installs, imports the application and GTK/Cairo bindings, and uninstalls in clean Fedora 44 and 45 containers. It attaches the `.deb`, `.rpm`, `SHA256SUMS` covering both packages, `shape-report.json`, and `shape-preview-*.png` only after all required steps pass. The Fedora containers are used during CI only; the installed app is native. A manual workflow dispatch can rebuild an existing tag using that tag's source. The workflow does not commit generated files back to `main`.

## Validation and limitations

Geometry, rendering, packaging, and simulated UI/clipboard contracts can be tested headlessly. The build environment used for this release lacks the GTK4 Python bindings and cannot fetch system packages. Actual GNOME desktop rendering, responsive toolbar/popover dismissal, MIME integration and clipboard import/export (including Copyous) still require smoke tests on Ubuntu. In particular, test all fill modes, switching from an outline-only shape to a filled shape, more than one page of shapes, and the compact toolbar. Confirm file-open launch and clipboard-first launch remain distinct. Test Copy & Close with a native Ubuntu screenshot. The Fedora package workflow also requires execution on GitHub Actions and live Fedora desktop smoke testing; a headless installation test does not validate clipboard or GUI behavior.

## Remove

```sh
sudo apt remove annotato
```

On Fedora:

```sh
sudo dnf remove annotato
```

Optionally remove `~/.config/annotato` to reset preferences.
