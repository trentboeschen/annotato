# Annotato 1.1.2

Formerly Screenshot Markup. Native Python/GTK4/Libadwaita/Cairo clipboard-first screenshot annotation and image markup editor. Intended for Ubuntu 24.04 and 26.04 GNOME, with Wayland and X11 clipboard helpers. No runtime network access or application-managed image history.

## Install or upgrade

    sudo apt install ./annotato_1.1.2_all.deb

The package replaces/conflicts with `screenshot-markup`, so APT may ask to remove the old package during installation. A compatibility launcher named `screenshot-markup` remains installed; existing shortcuts using that command still work. Preferences are read from the old configuration file if the new one is not present; Annotato writes its own preferences without deleting the old file. The desktop ID changes, so re-pin Annotato to the dock if the old pin disappears.

Search for Annotato, screenshot, markup, annotation, image editor or clipboard in Ubuntu's application list. Pin Annotato to the dock using its context menu. To launch from a terminal, run `annotato`.

Under Settings > Keyboard > View and Customize Shortcuts > Custom Shortcuts, add `annotato` with your preferred shortcut (e.g. Super+Shift+A). The installer does not change shortcut assignments or file defaults.

## Open image files

Annotato registers PNG, JPEG, GIF, BMP, TIFF, WebP, SVG, ICO and several portable bitmap formats with the desktop. Right-click a file in Files (Nautilus) and select Open With > Annotato, or use:

    annotato /path/to/image.png
    annotato first.png second.jpg

A file launch opens the requested file (one editor window per image) instead of importing the clipboard. A normal launch without file arguments requests the clipboard image after the window first receives keyboard focus. File import decodes to a raster image; animated GIF/WebP and multipage TIFF are not animation or page editors (only a decoded still image is used), and SVG is rasterized. PNG is the output format. WebP and SVG loader packages are explicit dependencies. An unreadable image produces an error; it does not silently substitute a clipboard image. Annotato is offered as an available handler and does not replace the user's default viewer.

## Use

Copy a screenshot using your normal capture tool. Launch Annotato; it requests the current clipboard image automatically once the window receives keyboard focus. Version 1.1.2 fixes a launch timing race: presenting the window does not guarantee that the Wayland compositor has delivered a clipboard offer. Annotato waits for the active-window notification and makes up to six asynchronous read attempts, 200 ms apart after failures, while the editor is focused and still empty. On success, exhaustion, focus loss after the first activation, manual paste, file opening, or close, automatic import stops. It does not continuously monitor the clipboard or require any new permissions or dependencies. If the window is not granted focus at launch, the first activation (e.g. by clicking the window) starts the import. If no image is available, use the Paste or Open icons, or drag a local image file onto the window.

The interface uses locally bundled Lucide/Feather-derived GTK symbolic icons for action and tool buttons, with hover tooltips and explicit accessibility labels. Version 1.1.1 fixes solid silhouettes and missing open-line icons: each visible stroke is converted into explicit filled outline geometry, preserving hollow interiors and theme-based recoloring on legacy and newer GTK. All menu icons use the same 20-pixel size as action icons. Color swatches and original vector shape previews use their actual graphical appearance. System-owned file/color picker dialogs retain their native controls.

The wide toolbar exposes all drawing and selection-edit actions. At approximately 980 logical text-scaled pixels, the drawing and selection-edit groups collapse into a hamburger popover, which shows the active tool and contains every hidden action. The shape picker, color palette, stroke/text/fill settings, Undo and Redo remain available. The toolbar never uses a horizontal scrolling container. The minimum window size is 420 × 300 logical pixels; resize the window to verify the compact layout on your display and text-scale setting.

Draw pen strokes, highlights, arrows, lines, rectangles, ellipses, text or shapes. The shape menu has 18 original vector designs; click to stamp or drag to size. Use the palette menu for preset colors and the custom color picker. Use the sliders menu for width, opacity, text size and fill. Select an annotation to move it by dragging, resize with Smaller/Larger, rotate in 15-degree steps, edit text, change styling or delete. Selection uses bounding boxes. Crop by dragging the region to keep; Redact creates an opaque black region in the flattened output (review before sharing). Undo/redo supports 40 operations. Fit returns to fit-to-window; zoom is centered and does not include panning.

- Ctrl+V: paste (replaces current image and annotations)
- Ctrl+C: copy flattened image, keep editor open
- Ctrl+Enter: copy flattened image and close
- Ctrl+O / Ctrl+S: open / save PNG
- Ctrl+Z / Ctrl+Shift+Z: undo / redo
- Delete: delete selected annotation

Copy & Close hands PNG bytes to wl-copy on Wayland or xclip on X11. These utilities may stay alive as clipboard owners until replaced; this is not a permanent application service. If the helper fails, the editor stays open and attempts normal GTK clipboard copy. Clipboard managers, including Copyous, remain independent; their retention policies still apply. Opening/pasting a new image replaces the current work; closing discards unsaved work. No image files are written unless Save PNG is used. Settings (tool, color, width, opacity, shape, text size, window size) are stored in ~/.config/annotato/settings.json. No position restoration is attempted on Wayland.

## Build

    ./build.sh

Requires dpkg-deb and standard shell utilities. Run the source directly with `/usr/bin/python3 app/main.py` after installing the dependencies listed in build.sh. Local SVG icons are adapted from Lucide (and Feather) for GTK symbolic rendering; the source snapshot uses some earlier/adapted paths rather than claiming byte-for-byte parity with a single upstream release. Original stroked SVGs are kept in `icons-source/`. To regenerate the GTK-compatible versions after editing, run `python3 tools/generate-symbolic-icons.py` with Inkscape installed. The generated fill-only SVGs are committed and packaged; neither Inkscape nor CairoSVG is a build/runtime dependency. See LUCIDE-LICENSE. The 18 stamp designs and the application icon remain original artwork. Application source license: MIT. The maintainer address in the package is a placeholder for local distribution.

## Validation and limitations

The build environment does not include PyGObject/GTK4/Libadwaita and cannot reach the package repositories. Python compilation, simulated focus/clipboard startup state-machine tests, Cairo drawing/model tests, icon SVG parsing/rendering (including comparison to original Lucide outlines and simulated symbolic recoloring), packaging metadata and source archive checks are possible, but live graphical launch, actual GTK symbolic recoloring, breakpoint layout, GNOME application search, MIME handler registration, real desktop file launch, clipboard import/persistence (including Copyous) and Ubuntu version compatibility require testing on the target desktop.

Suggested desktop smoke test:

1. Capture an image with Ubuntu's built-in screenshot tool. Launch with no arguments from a custom shortcut and confirm that it loads automatically without pressing Paste. Repeat from the dock and the application list, with Copyous enabled. Try a text-only clipboard: the editor should remain empty after the bounded retries, and later clipboard changes must not automatically replace the image. If focus is denied by the desktop, activate the Annotato window. Test that manual paste and file opening cancel any pending automatic import.
2. Resize the window past the breakpoint; verify the hamburger appears and exposes the same controls, and the active tool remains selected after resizing. Hover over each action icon, and test both light and dark themes.
3. Open a different PNG or JPEG in Nautilus with Annotato while a screenshot remains on the clipboard. Confirm the requested file appears. Try a WebP and SVG as well. Confirm that opening two files opens two windows.
4. Draw, highlight, stamp and add text, then Copy & Close and paste into another app. Repeat with Copyous enabled. Check full-resolution export, shape editing, crop, undo and redaction.
5. Run `annotato` from a terminal if startup fails to capture diagnostics. Use `gio mime image/png` to check the registered/recommended image handlers (the existing default should not change).

## Remove

    sudo apt remove annotato

Optional: remove ~/.config/annotato to reset preferences. The old ~/.config/screenshot-markup directory is left untouched.
