#!/usr/bin/env bash
# Run the identical step-load test against both clouds and build the comparison.
#   AWS_URL=https://<id>.execute-api.<region>.amazonaws.com \
#   AZURE_URL=https://<app>.azurewebsites.net/api ./scripts/run_cloud_benchmarks.sh
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AWS_URL:?set AWS_URL}" "${AZURE_URL:?set AZURE_URL}"
STAGES=${STAGES:-1,5,10,25,50}
N=${N:-200000}
python3 loadtest/loadtest.py --name aws-lambda      --url "$AWS_URL/compute?n=$N"   --stages "$STAGES"
python3 loadtest/loadtest.py --name azure-functions --url "$AZURE_URL/compute?n=$N" --stages "$STAGES"
python3 loadtest/report.py
