# GreenTech Analytics: Multi-cloud Serverless Climate Service

A prototype climate-data service built on the **NIST cloud computing model**. One REST/JSON API is deployed unchanged to **AWS Lambda** and **Azure Functions**, so the two clouds can be compared on deployment, scalability, performance and cost.

- **Live data:** OpenWeatherMap current weather and air pollution (REST over HTTPS)
- **Historical data:** Global Climate Change dataset, CO2 (OWID) plus global temperature anomaly (NASA GISTEMP), 1950–2025
- **Processing:** derived weather indicators, CO2 and temperature trends and correlation, a combined sustainability score, and statistics for any small uploaded dataset
- **Security:** HTTPS only, OAuth 2.0 client credentials (Cognito JWT authorizer on AWS, Entra ID or function keys on Azure), secrets in environment variables
- **Elasticity evidence:** every response carries `instance_id` and `cold_start`, and the bundled load tester counts how many instances each cloud starts

| Document | |
|---|---|
| Report (Tasks 1–6) | [`docs/REPORT.md`](docs/REPORT.md) · [`docs/REPORT.docx`](docs/REPORT.docx) |
| Architecture diagram | [`docs/architecture.png`](docs/architecture.png) |
| API documentation | [`docs/API.md`](docs/API.md) |
| Performance results | [`loadtest/results/summary.md`](loadtest/results/summary.md) · [`docs/loadtest_chart.png`](docs/loadtest_chart.png) |
| Deployment screenshots | [`docs/screenshots/`](docs/screenshots/) |

## Deployment links

| Cloud | Base URL |
|---|---|
| AWS Lambda | `https://<api-id>.execute-api.<region>.amazonaws.com`, filled in after `aws/deploy.sh` |
| Azure Functions | `https://<app>.azurewebsites.net/api`, filled in after `azure/deploy.sh` |

![architecture](docs/architecture.png)

## Repository layout

```
core/climate_core.py        shared business logic + router (stdlib only)
aws/lambda_function.py      Lambda adapter (HTTP API v2 events + EventBridge schedule)
aws/template.yaml           SAM IaC: HTTP API, Lambda x2, Cognito OAuth2, schedule
azure/function_app.py       Azure Functions adapter (Python v2 model, HTTP + timer triggers)
azure/deploy.sh             az CLI IaC: Flex Consumption app, HTTPS-only, TLS 1.2, scale limit
azure/enable_oauth.sh       Entra ID (OAuth 2.0) protection via App Service Authentication
data/global_climate_change.csv   historical dataset (rebuilt by scripts/build_dataset.py)
local/server.py             local dev server running the same router
loadtest/                   step-load tester + report/chart generator
tests/                      unit tests (core, router, Lambda adapter)
docs/                       report, API docs, diagram, screenshots
```

## 1. Prerequisites

- Python 3.11 or newer, and Git
- A free **OpenWeatherMap** API key: https://home.openweathermap.org/api_keys (it can take up to 2 hours to activate). Without one, the service falls back to keyless Open-Meteo.
- **AWS:** a free-tier account, the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) (`aws configure`) and the [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
- **Azure:** a free account, the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) (`az login`) and [Azure Functions Core Tools v4](https://learn.microsoft.com/azure/azure-functions/functions-run-local)

```bash
cp .env.example .env        # put OPENWEATHER_API_KEY in it; never commit .env
set -a; source .env; set +a
```

## 2. Run and test locally

```bash
python -m unittest discover -s tests -v           # 13 tests
python local/server.py --port 8080
curl "http://127.0.0.1:8080/insights?city=Bengaluru"
curl "http://127.0.0.1:8080/history?country=India&from=1990&series=false"
curl -X POST -H "Content-Type: text/csv" --data-binary $'year,temp\n2000,14.1\n2001,14.3' http://127.0.0.1:8080/process
```

To exercise the Lambda package inside the official Lambda runtime container (Docker):
```bash
./aws/build.sh
docker run --rm -p 9000:8080 -v "$PWD/aws/build:/var/task:ro" public.ecr.aws/lambda/python:3.12 lambda_function.lambda_handler
curl -XPOST localhost:9000/2015-03-31/functions/function/invocations \
  -d '{"rawPath":"/history","queryStringParameters":{"country":"India"},"requestContext":{"http":{"method":"GET"}}}'
```

### Run both clouds' official runtimes locally (Docker)
```bash
./aws/build.sh && sam local start-api -t aws/template.yaml -p 3100      # API Gateway + Lambda emulation
./azure/build.sh && docker run -d -p 7071:80 -v "$PWD/azure:/home/site/wwwroot" \
  -e AzureWebJobsScriptRoot=/home/site/wwwroot -e FUNCTIONS_WORKER_RUNTIME=python \
  -e AzureWebJobsStorage="<Azurite connection string>" mcr.microsoft.com/azure-functions/python:4-python3.12
```
On an x86 machine, change `Architectures` in the template to `[x86_64]` for the local run. Screenshots from these runs are in [`docs/screenshots/local/`](docs/screenshots/local/).

## 3. Deploy to AWS (Lambda + API Gateway + Cognito)

```bash
AWS_REGION=ap-south-1 ./aws/deploy.sh
```
The script prints `ApiUrl`, `TokenUrl` and `ClientId`, plus the command that reveals the client secret. Test it:
```bash
curl "$API_URL/health"                                   # public
curl -i "$API_URL/insights?city=Bengaluru"               # 401: token required
TOKEN=$(curl -s -u "$CLIENT_ID:$CLIENT_SECRET" -d "grant_type=client_credentials&scope=climate-api/read" "$TOKEN_URL" | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -H "Authorization: Bearer $TOKEN" "$API_URL/insights?city=Bengaluru"
```
Remove everything with `sam delete --stack-name greentech-climate`.

## 4. Deploy to Azure (Functions, Flex Consumption)

```bash
LOCATION=centralindia ./azure/deploy.sh                  # prints the base URL
KEY=$(az functionapp keys list -g greentech-rg -n <app> --query functionKeys.default -o tsv)
curl "https://<app>.azurewebsites.net/api/health"
curl "https://<app>.azurewebsites.net/api/insights?city=Bengaluru&code=$KEY"
# optional: require Entra ID OAuth 2.0 tokens as well
RG=greentech-rg APP=<app> ./azure/enable_oauth.sh
```
Remove everything with `az group delete -n greentech-rg`.

## 5. Scalability and performance test

```bash
AWS_URL=https://<api-id>.execute-api.<region>.amazonaws.com \
AZURE_URL=https://<app>.azurewebsites.net/api \
./scripts/run_cloud_benchmarks.sh
```
The script runs 1, 5, 10, 25 and 50 concurrent clients against both clouds and writes `loadtest/results/*.json`, `summary.md` and `docs/loadtest_chart.png`. Copy the c=50 row into the table in `docs/REPORT.md` §5. The `local-baseline` run in the repository was measured on a single local server for comparison.

Run against protected endpoints with OAuth:
```bash
python loadtest/loadtest.py --name aws-insights --url "$API_URL/insights?city=London" \
  --token-url "$TOKEN_URL" --client-id "$CLIENT_ID" --client-secret "$CLIENT_SECRET" --scope climate-api/read
```

## 6. Rebuild the dataset

```bash
python scripts/build_dataset.py        # downloads OWID CO2 + NASA GISTEMP and writes data/global_climate_change.csv
```
To use the Kaggle download directly instead, set `CLIMATE_DATA_FILE` to a CSV with the same columns: `year,country,iso_code,co2_mt,co2_per_capita_t,population,global_temp_anomaly_c`.

## Data attribution
- CO2 data: Our World in Data, https://github.com/owid/co2-data (CC BY 4.0)
- Temperature: NASA GISS Surface Temperature Analysis v4 (GISTEMP), public domain
- Live weather: OpenWeatherMap (https://openweathermap.org/api); fallback Open-Meteo (CC BY 4.0)
