#!/usr/bin/env bash
set -euo pipefail

APP_ID="osu-bpm-analizer"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA/$APP_ID"
BIN="$HOME/.local/bin"
APPS="$DATA/applications"
PY="${PYTHON:-python3}"

say() { printf '\033[1;35m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }

need_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"
    elif command -v sudo >/dev/null 2>&1; then sudo "$@"
    elif command -v doas >/dev/null 2>&1; then doas "$@"
    else warn "Run as root: $*"; return 1
    fi
}

python_ok() {
    command -v "$PY" >/dev/null 2>&1 || return 1
    "$PY" - <<'PYCHECK' >/dev/null 2>&1
import sys, tkinter, venv, ensurepip
assert sys.version_info >= (3, 8)
tkinter.Tcl()
PYCHECK
}

install_system_packages() {
    if [ -r /etc/os-release ]; then . /etc/os-release; fi
    say "Installing Python, Tk and venv for ${PRETTY_NAME:-this system}"
    if command -v apt-get >/dev/null 2>&1; then
        need_root apt-get update
        need_root apt-get install -y python3 python3-venv python3-pip python3-tk libsndfile1 || true
    elif command -v dnf >/dev/null 2>&1; then
        need_root dnf install -y python3 python3-pip python3-tkinter libsndfile || true
    elif command -v yum >/dev/null 2>&1; then
        need_root yum install -y python3 python3-pip python3-tkinter libsndfile || true
    elif command -v pacman >/dev/null 2>&1; then
        need_root pacman -S --needed --noconfirm python python-pip tk libsndfile || true
    elif command -v zypper >/dev/null 2>&1; then
        need_root zypper --non-interactive install python3 python3-pip python3-tk libsndfile1 || true
    elif command -v apk >/dev/null 2>&1; then
        need_root apk add python3 py3-pip py3-tkinter libsndfile gcc musl-dev python3-dev || true
    elif command -v xbps-install >/dev/null 2>&1; then
        need_root xbps-install -Sy python3 python3-pip python3-tkinter libsndfile || true
    elif command -v eopkg >/dev/null 2>&1; then
        need_root eopkg install -y python3 python3-tkinter libsndfile || true
    elif command -v emerge >/dev/null 2>&1; then
        warn "Gentoo: enable the 'tk' USE flag for dev-lang/python and emerge media-libs/libsndfile."
    elif command -v nix-env >/dev/null 2>&1 || [ -e /etc/NIXOS ]; then
        warn "NixOS: run   nix-shell -p 'python3.withPackages (p: [p.tkinter])'   and start this script again inside it."
    else
        warn "Unknown package manager. Install Python 3.8+ with tkinter and venv, then run this script again."
    fi
}

if ! python_ok; then
    install_system_packages
fi
if ! python_ok; then
    warn "Python 3.8+ with tkinter and venv is still missing. Install it and run this script again."
    exit 1
fi

say "Copying the app to $DEST"
mkdir -p "$DEST/app" "$BIN" "$APPS"
rm -rf "$DEST/app/bpm_analyzer"
cp -r "$SRC/bpm_analyzer" "$SRC/app.py" "$SRC/icono.png" "$SRC/logo.png" "$SRC/requirements.txt" "$DEST/app/"
find "$DEST/app" -name '__pycache__' -type d -prune -exec rm -rf {} +

say "Creating the Python environment"
if [ ! -x "$DEST/venv/bin/python" ]; then
    "$PY" -m venv "$DEST/venv"
fi
"$DEST/venv/bin/python" -m pip install --upgrade pip wheel >/dev/null
if ! "$DEST/venv/bin/python" -m pip install -r "$DEST/app/requirements.txt"; then
    warn "Some packages failed. Retrying without the optional ones (drag and drop / playback)."
    "$DEST/venv/bin/python" -m pip install numpy scipy soundfile
    "$DEST/venv/bin/python" -m pip install miniaudio || warn "miniaudio failed: playback will be disabled (install gcc and python3-dev, then run again)."
    "$DEST/venv/bin/python" -m pip install tkinterdnd2 || warn "tkinterdnd2 failed: use Ctrl+O instead of drag and drop."
fi

say "Creating the launcher"
cat > "$BIN/$APP_ID" <<LAUNCH
#!/usr/bin/env bash
cd "$DEST/app"
exec "$DEST/venv/bin/python" app.py "\$@"
LAUNCH
chmod +x "$BIN/$APP_ID"

cat > "$BIN/$APP_ID-cli" <<LAUNCH
#!/usr/bin/env bash
cd "$DEST/app"
exec "$DEST/venv/bin/python" -m bpm_analyzer "\$@"
LAUNCH
chmod +x "$BIN/$APP_ID-cli"

cat > "$APPS/$APP_ID.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=osu! BPM Analizer
Comment=BPM detection and SV normalizer for osu!
Exec=$BIN/$APP_ID %F
Icon=$DEST/app/icono.png
Terminal=false
Categories=AudioVideo;Audio;Utility;
MimeType=audio/mpeg;audio/ogg;audio/x-wav;audio/flac;audio/x-flac;audio/x-aiff;
StartupWMClass=osu-bpm-analizer
DESK
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" >/dev/null 2>&1 || true

say "Done. Open it from your applications menu or run:  $APP_ID"
case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "$BIN is not in your PATH. Add it, or run $BIN/$APP_ID" ;;
esac
