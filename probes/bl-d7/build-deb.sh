#!/bin/sh
# Prototype .deb for BL-D7. Usage: build-deb.sh VERSION OUT_DIR REPO_ROOT
set -eu
version=$1; out=$2; repo=${3:-$PWD}; mkdir -p "$out"
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/DEBIAN" "$root/usr/lib/aterm" "$root/usr/bin" \
         "$root/usr/share/applications" \
         "$root/usr/share/icons/hicolor/256x256/apps"
cp -a "$repo/aterm" "$root/usr/lib/aterm/"
cat > "$root/usr/bin/aterm" <<'WRAP'
#!/bin/sh
PYTHONPATH=/usr/lib/aterm exec /usr/bin/python3 -m aterm "$@"
WRAP
chmod 0755 "$root/usr/bin/aterm"
sed -e 's|@EXEC@|aterm|g' -e 's|@ICON@|io.github.aterm.Aterm|g' \
    -e 's|@APP_ID@|io.github.aterm.Aterm|g' \
    "$repo/packaging/aterm.desktop.in" > "$root/usr/share/applications/io.github.aterm.Aterm.desktop" 2>/dev/null || \
    printf '[Desktop Entry]\nType=Application\nName=ATerm\nExec=aterm\nIcon=io.github.aterm.Aterm\n' > "$root/usr/share/applications/io.github.aterm.Aterm.desktop"
if [ -f "$repo/packaging/icons/io.github.aterm.Aterm-256.png" ]; then
  cp "$repo/packaging/icons/io.github.aterm.Aterm-256.png" "$root/usr/share/icons/hicolor/256x256/apps/io.github.aterm.Aterm.png"
fi
cat > "$root/DEBIAN/control" <<CTL
Package: aterm
Version: $version
Section: devel
Priority: optional
Architecture: all
Depends: python3, python3-gi, gir1.2-gtk-3.0, gir1.2-vte-2.91, tmux
Maintainer: Pavlo Sidelov <pavlo@essentialai.uk>
Description: ATerm - terminal work organised by project
 A single-window Ubuntu app that keeps one tmux session per terminal.
CTL
for script in postinst postrm; do
  cat > "$root/DEBIAN/$script" <<'MS'
#!/bin/sh
set -e
if [ "$1" = configure ] || [ "$1" = remove ]; then
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications 2>/dev/null || true
  fi
fi
MS
  chmod 0755 "$root/DEBIAN/$script"
done
dpkg-deb --build --root-owner-group "$root" "$out/aterm_${version}_all.deb" >/dev/null
echo "built $out/aterm_${version}_all.deb"
