#!/usr/bin/env bash
# Deploy to Azure Functions (Flex Consumption / serverless plan).
# Prereqs: az login ; Azure Functions Core Tools v4 (func) installed.
set -euo pipefail
cd "$(dirname "$0")"
RG=${RG:-greentech-rg}
LOCATION=${LOCATION:-centralindia}
SUFFIX=${SUFFIX:-$RANDOM}
STORAGE=${STORAGE:-greentechst$SUFFIX}
APP=${APP:-greentech-climate-$SUFFIX}

./build.sh
az group create -n "$RG" -l "$LOCATION" -o none
az storage account create -n "$STORAGE" -g "$RG" -l "$LOCATION" --sku Standard_LRS \
   --min-tls-version TLS1_2 --allow-blob-public-access false -o none
az functionapp create -g "$RG" -n "$APP" --storage-account "$STORAGE" \
   --flexconsumption-location "$LOCATION" --runtime python --runtime-version 3.12 \
   --instance-memory 512 -o none
az functionapp update -g "$RG" -n "$APP" --set httpsOnly=true -o none
az functionapp config set -g "$RG" -n "$APP" --min-tls-version 1.2 --ftps-state Disabled -o none
az functionapp config appsettings set -g "$RG" -n "$APP" -o none --settings \
   OPENWEATHER_API_KEY="${OPENWEATHER_API_KEY:-}" WEATHER_CACHE_TTL_S=300 \
   SNAPSHOT_CITIES="Bengaluru,London,New York,Tokyo,Sydney" REGION_NAME="$LOCATION"
# Elasticity: allow scale-out to 40 instances (Flex Consumption default max is 100)
az functionapp scale config set -g "$RG" -n "$APP" --maximum-instance-count 40 -o none || true

func azure functionapp publish "$APP" --python

echo "Base URL : https://$APP.azurewebsites.net/api"
echo "Func key : az functionapp keys list -g $RG -n $APP --query functionKeys.default -o tsv"
