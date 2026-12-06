#!/usr/bin/env bash
# Assemble the Lambda deployment package into aws/build/ (no third-party deps).
set -euo pipefail
cd "$(dirname "$0")"
rm -rf build && mkdir -p build/data
cp lambda_function.py ../core/climate_core.py build/
cp ../data/global_climate_change.csv build/data/
(cd build && zip -qr ../greentech-lambda.zip .)
echo "Built aws/build/ and aws/greentech-lambda.zip ($(du -h greentech-lambda.zip | cut -f1))"
