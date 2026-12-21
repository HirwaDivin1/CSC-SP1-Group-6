#!/bin/bash
# Entry point for the finals demo: runs lab/run_demo.sh (needs Docker; run with sudo).
exec "$(dirname "$0")/lab/run_demo.sh" "$@"
