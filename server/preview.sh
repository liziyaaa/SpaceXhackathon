#!/usr/bin/env bash
# 由 ECS 上的临时非特权服务在版本目录内运行，无需修改系统 Python。
set -euo pipefail
test "$(id -u)" -ne 0
test -f demo.py && test -f test_demo.py && test -f requirements.txt
: "${STATE_DIRECTORY:?需要独立的状态目录}"
export SPACEXAI_DEMO_PORT=18786
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
export PIP_DISABLE_PIP_VERSION_CHECK=1
env_dir="$STATE_DIRECTORY/venv-$(sha256sum requirements.txt | cut -c1-16)"
if ! test -f "$env_dir/ready"; then
    python3 -m venv "$env_dir"
    "$env_dir/bin/python" -m pip install --no-cache-dir --only-binary=:all: --retries 2 --timeout 18 -r requirements.txt
    "$env_dir/bin/python" -m pip check
    touch "$env_dir/ready"
fi
"$env_dir/bin/python" test_demo.py
exec "$env_dir/bin/python" demo.py --no-browser
