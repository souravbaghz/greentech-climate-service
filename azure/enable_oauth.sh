#!/usr/bin/env bash
# Turn on App Service Authentication ("Easy Auth") with Microsoft Entra ID so the
# protected endpoints also require an OAuth 2.0 bearer token (client-credentials).
# Usage: RG=greentech-rg APP=greentech-climate-12345 ./enable_oauth.sh
set -euo pipefail
: "${RG:?set RG}" "${APP:?set APP}"
TENANT=$(az account show --query tenantId -o tsv)

# 1. App registration that represents the API (audience) + a client secret for callers
API_APP_ID=$(az ad app create --display-name "$APP-api" --identifier-uris "api://$APP" \
              --sign-in-audience AzureADMyOrg --query appId -o tsv)
az ad sp create --id "$API_APP_ID" -o none || true
CLIENT_APP_ID=$(az ad app create --display-name "$APP-client" --query appId -o tsv)
az ad sp create --id "$CLIENT_APP_ID" -o none || true
CLIENT_SECRET=$(az ad app credential reset --id "$CLIENT_APP_ID" --query password -o tsv)

# 2. Enable Easy Auth: unauthenticated -> 401, health/compute stay public
az webapp auth update -g "$RG" -n "$APP" --enabled true \
   --action Return401 --excluded-paths "[\"/api/health\",\"/api/compute\"]" -o none
az webapp auth microsoft update -g "$RG" -n "$APP" --client-id "$API_APP_ID" \
   --issuer "https://login.microsoftonline.com/$TENANT/v2.0" \
   --allowed-audiences "api://$APP" "$API_APP_ID" --yes -o none

cat <<OUT
OAuth 2.0 enabled.
Token endpoint : https://login.microsoftonline.com/$TENANT/oauth2/v2.0/token
client_id      : $CLIENT_APP_ID
client_secret  : (printed once below - store it in a secret manager / env var)
$CLIENT_SECRET
scope          : api://$APP/.default
OUT
