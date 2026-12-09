#!/bin/sh
set -eu
QA_PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -x "$QA_PROJECT_DIR/.venv/bin/python" ]; then
  QA_LOCAL_PYTHON="$QA_PROJECT_DIR/.venv/bin/python"
else
  QA_LOCAL_PYTHON=$(command -v python3)
fi
# Local Chrome belongs on this device; never inherit the public tunnel settings.
unset QA_WEB_PUBLIC_ORIGIN QA_WEB_AUTH_FILE
export QA_WEB_RUN_DIR="$QA_PROJECT_DIR/grants-qa-agent/target/qa-local"
export QA_WEB_VISIBLE_BROWSER=true
export QA_REPORT_HEADLESS=false
export QA_WEB_FORWARD_LOCAL_MODEL=false
export PYTHONDONTWRITEBYTECODE=1
cd "$QA_PROJECT_DIR/grants-qa-agent"
exec "$QA_LOCAL_PYTHON" -u -m qa_agent --web --visible-browser --port "${QA_LOCAL_PORT:-8766}" "$@"
