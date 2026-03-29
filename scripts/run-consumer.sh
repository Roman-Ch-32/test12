#!/usr/bin/env bash
set -euo pipefail

/app/scripts/bootstrap.sh
/app/scripts/wait-for-services.sh

python -m app.prepare_topology

exec faststream run app.consumer:application
