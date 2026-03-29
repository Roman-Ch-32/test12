#!/usr/bin/env bash
set -euo pipefail

/app/scripts/bootstrap.sh
/app/scripts/wait-for-services.sh

python -m app.prepare_topology
alembic upgrade head

exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
