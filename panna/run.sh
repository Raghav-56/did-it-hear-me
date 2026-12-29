#!/usr/bin/env bash
# The same as "python3 start.py", for people who reach for a shell script.
exec python3 "$(dirname "$0")/start.py" "$@"
