#!/bin/bash
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
    printf '%s\n' 'Complete the macOS setup in README.md first.'
    read -r -p 'Press Return to close.'
    exit 1
fi
exec .venv/bin/python crawlnoder.py --web
