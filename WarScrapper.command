#!/bin/bash
# Double-click to start War Scrapper (opens http://127.0.0.1:8770 in your browser).
cd "$(dirname "$0")"
if ! command -v uv >/dev/null 2>&1 || ! command -v ffmpeg >/dev/null 2>&1; then
  command -v brew >/dev/null 2>&1 || { echo "Install Homebrew first: https://brew.sh"; exit 1; }
  command -v uv >/dev/null 2>&1 || brew install uv
  command -v ffmpeg >/dev/null 2>&1 || brew install ffmpeg
fi
uv sync -q
uv run python run.py "$@"
