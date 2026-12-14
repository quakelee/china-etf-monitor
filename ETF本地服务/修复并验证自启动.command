#!/bin/zsh
set -eu
cd "${0:A:h}"
python=/opt/miniconda3/bin/python3
if [[ ! -x "$python" ]]; then python="$(command -v python3)"; fi
"$python" -B manage.py verify
"$python" -B manage.py status
print '验证通过。今后登录时由系统自动启动。'
