#!/usr/bin/env bash
set -eu
APP_ID="osu-bpm-analizer"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/$APP_ID/app" "$DATA/$APP_ID/venv"
rm -f "$HOME/.local/bin/$APP_ID" "$HOME/.local/bin/$APP_ID-cli" "$DATA/applications/$APP_ID.desktop"
echo "Removed. Your library and settings are kept in $DATA/osu-BPM-Analizer (delete that folder to erase them)."
