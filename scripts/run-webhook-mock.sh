#!/usr/bin/env bash
set -euo pipefail

/app/scripts/bootstrap.sh

exec uvicorn app.webhook_mock:app --host 0.0.0.0 --port 8080 --reload
