#!/bin/zsh
set -eu
cd "${0:A:h}"
python=/opt/miniconda3/bin/python3
if [[ ! -x "$python" ]]; then python="$(command -v python3)"; fi
if [[ -f "$HOME/Library/LaunchAgents/local.etfboard.agent.plist" && -f "$HOME/Library/Application Support/LocalETFBoard/server.py" ]]; then
    "$python" -B manage.py start
else
    "$python" -B manage.py install
fi
/usr/bin/open 'http://127.0.0.1:8717/'
