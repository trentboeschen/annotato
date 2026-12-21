#!/bin/sh
# Build on Fedora (or a Fedora container); output one architecture-neutral RPM.
set -eu
cd "$(dirname "$0")"
VERSION=$(cat VERSION)
if ! printf '%s\n' "$VERSION" | grep -Eq '^[0-9]+(\.[0-9]+){2}$'; then
    echo "Invalid VERSION: $VERSION" >&2
    exit 1
fi
if ! command -v rpmbuild >/dev/null 2>&1; then
    echo 'rpmbuild is required. On Fedora: sudo dnf install rpm-build' >&2
    exit 1
fi
out=${1:-dist}
mkdir -p "$out"
out=$(cd "$out" && pwd)
top=$(mktemp -d)
trap 'rm -rf "$top"' EXIT
trap 'exit 1' HUP INT TERM
mkdir -p "$top/SOURCES" "$top/RPMS" "$top/source/annotato-$VERSION"
# Use the working tree, not git archive: local builds can include uncommitted SVGs.
# An explicit allowlist keeps .git, dist and unrelated files out of the RPM source.
stage="$top/source/annotato-$VERSION"
cp -R app icons-source packaging shapes-source tests tools "$stage/"
cp VERSION LICENSE LUCIDE-LICENSE README.md build.sh build-rpm.sh "$stage/"
find "$stage" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$stage" -type f -name '*.pyc' -delete
rm -f "$stage/app/generated_shapes.py"
tar -C "$top/source" -czf "$top/SOURCES/annotato-$VERSION.tar.gz" "annotato-$VERSION"
rpmbuild -bb \
    --define "_topdir $top" \
    --define "annotato_version $VERSION" \
    packaging/annotato.spec
package="$top/RPMS/noarch/annotato-$VERSION-1.noarch.rpm"
test -f "$package"
test "$(rpm -qp --qf '%{NAME} %{VERSION} %{RELEASE} %{ARCH}' "$package")" = "annotato $VERSION 1 noarch"
rpm -qpl "$package"
rpm -qpR "$package"
install -m 0644 "$package" "$out/"
printf 'Built %s\n' "$out/$(basename "$package")"
