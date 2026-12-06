#!/usr/bin/env bash
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${IMAGE:-python:3.11-bullseye}"

build_here() {
    cd "$SRC"
    local py="${PYTHON:-python3}"
    "$py" -m venv .build-venv
    .build-venv/bin/python -m pip install --upgrade pip wheel
    .build-venv/bin/python -m pip install -r requirements.txt pyinstaller
    .build-venv/bin/pyinstaller --noconfirm --onefile --windowed --name osu-BPM-Analizer \
        --add-data "icono.png:." --add-data "logo.png:." --collect-all tkinterdnd2 \
        --hidden-import scipy.ndimage --hidden-import scipy.signal \
        --exclude-module matplotlib --exclude-module pandas --exclude-module IPython app.py
    mv -f dist/osu-BPM-Analizer ./osu-BPM-Analizer-linux-"$(uname -m)"
    rm -rf dist build .build-venv osu-BPM-Analizer.spec
    echo "Built: $SRC/osu-BPM-Analizer-linux-$(uname -m)"
}

if [ "${1:-}" = "--container" ]; then
    ENGINE="$(command -v podman || command -v docker || true)"
    if [ -z "$ENGINE" ]; then echo "Install podman or docker, or run without --container." >&2; exit 1; fi
    exec "$ENGINE" run --rm -v "$SRC:/src:Z" -w /src "$IMAGE" bash -c \
        "apt-get update -qq && apt-get install -y -qq binutils >/dev/null && bash linux/build.sh && chown $(id -u):$(id -g) osu-BPM-Analizer-linux-*"
fi
build_here
