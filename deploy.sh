#!/bin/bash
# Deploys the code on master to the live API on PythonAnywhere.
# GitHub runs it after every merge to master (see .github/workflows/main.yml).
#
# ssh asks for the PythonAnywhere password, unless you have set up an SSH
# key there. The password is never stored, printed or passed as an argument.
#
# Override any of these in the environment to deploy somewhere else.
set -euo pipefail

PA_USER=${PA_USER:-jojimi}
PA_DOMAIN=${PA_DOMAIN:-$PA_USER.pythonanywhere.com}
PROJ_DIR=${PROJ_DIR:-msn}
VENV=${VENV:-msn-venv}

echo "Deploying ~/$PROJ_DIR to $PA_DOMAIN as $PA_USER (virtualenv $VENV)"

ssh "$PA_USER@ssh.pythonanywhere.com" \
    "cd ~/'$PROJ_DIR' && git pull --ff-only origin master && VENV='$VENV' PA_DOMAIN='$PA_DOMAIN' ./rebuild.sh"
