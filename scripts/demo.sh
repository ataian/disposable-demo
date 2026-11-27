#!/usr/bin/env bash
set -euo pipefail

demo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
if [[ $# == 1 && ( $1 == start || $1 == user ) ]]; then
    exec python3 -I "$demo_dir/demo_accounts.py" "$1"
fi
exec python3 -I "$demo_dir/demo_state.py" "$@"
