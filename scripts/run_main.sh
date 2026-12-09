#!/usr/bin/env bash
# Run a locked campaign plan. The earlier tag-based driver is preserved at 0449ce4.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$here/../remediation/campaign/runner.py" run "$@"
