#!/bin/bash
# Runs on PythonAnywhere, after the new code has been pulled: installs
# needed packages and restarts the web app. deploy.sh calls this.
set -euo pipefail

: "${VENV:?Set VENV to the name of the virtualenv.}"
: "${PA_DOMAIN:?Set PA_DOMAIN, e.g. USERNAME.pythonanywhere.com.}"

echo "Installing packages into $VENV"
"$HOME/.virtualenvs/$VENV/bin/pip" install --quiet -r requirements.txt

# The API names this commit in the X-App-Version header of every answer,
# which is how the deploy job knows when the new code is answering.
git rev-parse HEAD > VERSION
echo "Deployed commit $(cat VERSION)"

# PythonAnywhere restarts a web app when its WSGI file is touched. The file
# is named after the domain, with each dot replaced by an underscore.
WSGI_FILE="/var/www/${PA_DOMAIN//./_}_wsgi.py"
if [ ! -f "$WSGI_FILE" ]; then
    echo "No WSGI file at $WSGI_FILE. Is PA_DOMAIN right?" >&2
    exit 1
fi
touch "$WSGI_FILE"
echo "Restarted https://$PA_DOMAIN"
