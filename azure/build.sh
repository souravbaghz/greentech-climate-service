#!/usr/bin/env bash
# Copy the shared core + dataset next to function_app.py so the Function App is self-contained.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p data
cp ../core/climate_core.py .
cp ../data/global_climate_change.csv data/
echo "Azure function folder ready: $(pwd)"
