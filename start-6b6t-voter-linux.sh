#!/bin/sh
cd "$(dirname "$0")" || exit 1
exec python3 6b6t_voter_v2.py "$@"
