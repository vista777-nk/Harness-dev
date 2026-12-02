#!/usr/bin/env bash
# Build the Ubuntu 26.04 one-file executable and .deb package.
#
# Run from the repository root on Ubuntu 26.04 x86_64:
#
#     bash packaging/linux/build.sh
#
# This script cannot run on Windows and does not cross-compile. Set
# HARNESS_BUILD_VENV to reuse an existing virtual environment.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
VENV="${HARNESS_BUILD_VENV:-$ROOT/.venv-linux}"

if [ "$(uname -s)" != "Linux" ]; then
    echo "this build must run on Linux (target: Ubuntu 26.04 x86_64)" >&2
    exit 1
fi
if ! command -v dpkg-deb >/dev/null 2>&1; then
    echo "dpkg-deb is required; install the dpkg package" >&2
    exit 1
fi

bootstrap_pip() {
    local script
    script="$(mktemp)"
    echo "pip is missing in $VENV; bootstrapping it from bootstrap.pypa.io" >&2
    "$PYTHON" - "$script" <<'PY'
import sys
import urllib.request

urllib.request.urlretrieve("https://bootstrap.pypa.io/get-pip.py", sys.argv[1])
PY
    "$VENV/bin/python" "$script" --quiet
    rm -f "$script"
}

if [ ! -x "$VENV/bin/python" ]; then
    if ! "$PYTHON" -m venv "$VENV" 2>/dev/null; then
        # Ubuntu may lack python3.14-venv/ensurepip. A venv without pip is
        # still usable after bootstrapping pip inside it.
        rm -rf "$VENV"
        "$PYTHON" -m venv --without-pip "$VENV"
    fi
fi
if ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
    bootstrap_pip
fi

"$VENV/bin/python" -m pip install --disable-pip-version-check \
    -e ".[packaging]" "secretstorage>=3.3,<4"

"$VENV/bin/pyinstaller" packaging/linux/Harness.spec --noconfirm --clean

VERSION="$("$VENV/bin/python" -c 'import harness; print(harness.__version__)')"
ARCH="$(dpkg --print-architecture)"
PKG_NAME="harness-workbench"
# Build the package tree on the native filesystem. Building under /mnt/<drive>
# on WSL leaves the control directory at 0777, which dpkg-deb rejects.
PKG_BUILD_ROOT="${TMPDIR:-/tmp}/harness-deb-build"
PKG_ROOT="$PKG_BUILD_ROOT/$PKG_NAME"
trap 'rm -rf "$PKG_BUILD_ROOT"' EXIT

rm -rf "$PKG_BUILD_ROOT"
install -Dm755 "$ROOT/dist/Harness" "$PKG_ROOT/opt/harness/Harness"
install -Dm644 "$ROOT/packaging/linux/harness.desktop" \
    "$PKG_ROOT/usr/share/applications/harness.desktop"
install -Dm644 "$ROOT/packaging/linux/harness.svg" \
    "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps/harness.svg"
install -Dm644 "$ROOT/packaging/linux/README.package" \
    "$PKG_ROOT/usr/share/doc/$PKG_NAME/README"
install -d "$PKG_ROOT/usr/bin"
ln -s /opt/harness/Harness "$PKG_ROOT/usr/bin/harness"

mkdir -p "$PKG_ROOT/DEBIAN"
SIZE_KB="$(du -sk "$PKG_ROOT" | cut -f1)"
sed -e "s/@VERSION@/$VERSION/g" \
    -e "s/@ARCH@/$ARCH/g" \
    -e "s/@SIZE_KB@/$SIZE_KB/g" \
    "$ROOT/packaging/linux/deb/control.in" > "$PKG_ROOT/DEBIAN/control"

DEB_PATH="$ROOT/dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"
rm -f "$DEB_PATH"
dpkg-deb --root-owner-group --build "$PKG_ROOT" "$DEB_PATH"

echo "Built: $ROOT/dist/Harness"
echo "Built: $DEB_PATH"
sha256sum "$ROOT/dist/Harness" "$DEB_PATH"
