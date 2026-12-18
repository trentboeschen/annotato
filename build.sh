#!/bin/sh
set -eu
cd "$(dirname "$0")"
VERSION=$(cat VERSION)
if ! printf '%s\n' "$VERSION" | grep -Eq '^[0-9]+(\.[0-9]+){2}$'; then
    echo "Invalid VERSION: $VERSION" >&2
    exit 1
fi
python3 tools/generate_shapes.py
out=${1:-.}
mkdir -p "$out"
root=$(mktemp -d)
chmod 755 "$root"
trap 'rm -rf "$root"' EXIT HUP INT TERM
install -d "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/annotato" "$root/usr/share/applications" "$root/usr/share/icons/hicolor/scalable/apps" "$root/usr/share/doc/annotato/shapes-source"
cat > "$root/DEBIAN/control" <<CONTROL
Package: annotato
Version: ${VERSION}
Architecture: all
Maintainer: Annotato contributors <maintainer@example.invalid>
Section: graphics
Priority: optional
Depends: python3, python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-4.0 (>= 4.10), gir1.2-adw-1 (>= 1.4), gir1.2-gdkpixbuf-2.0, gir1.2-pango-1.0, librsvg2-common, webp-pixbuf-loader, desktop-file-utils, wl-clipboard, xclip
Description: Annotato clipboard-first screenshot annotation and image markup editor
 Native GTK editor with drawing, highlighting, text, vector shapes,
 cropping, redaction and clipboard export. Opens supported image files
 directly from the desktop or automatically loads the clipboard image.
CONTROL
install -m 755 packaging/launcher "$root/usr/bin/annotato"
install -m 644 app/*.py "$root/usr/share/annotato/"
cp -R app/icons "$root/usr/share/annotato/"
install -m 644 packaging/*.desktop "$root/usr/share/applications/"
install -m 644 packaging/*.svg "$root/usr/share/icons/hicolor/scalable/apps/"
install -m 644 README.md "$root/usr/share/doc/annotato/README.md"
install -m 644 shapes-source/README.md "$root/usr/share/doc/annotato/shapes-source/README.md"
cat LICENSE LUCIDE-LICENSE > "$root/usr/share/doc/annotato/copyright"
install -m 644 LUCIDE-LICENSE "$root/usr/share/doc/annotato/LUCIDE-LICENSE"
dpkg-deb --root-owner-group --build "$root" "$out/annotato_${VERSION}_all.deb"
