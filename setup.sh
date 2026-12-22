#!/bin/sh
# Sounding Line - a persistent memory for Claude Code. Setup for Linux and macOS.
#
# In the folder of this repository (sounding-line):
#   sh setup.sh              options: sh setup.sh --help
#
# This only finds a Python 3.9 or later; install.py does the work, the same on every system.
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
for py in python3 python python3.14 python3.13 python3.12 python3.11 python3.10 python3.9; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
        exec "$py" "$here/install.py" "$@"
    fi
done
echo "Python 3.9 or later was not found." >&2
echo "  Debian, Ubuntu: sudo apt install python3 python3-venv      macOS: brew install python3" >&2
exit 1
