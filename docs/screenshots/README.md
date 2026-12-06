# Deployment evidence: screenshot checklist

After deploying, save the screenshots in this folder with these names. The report and README link to them.

| # | File | What to capture |
|---|---|---|
| 1 | `aws-lambda-console.png` | Lambda console: `greentech-climate-api` overview with the API Gateway trigger |
| 2 | `aws-api-response.png` | Browser or terminal: `GET <AWS_URL>/insights?city=Bengaluru` returning 200 JSON, with `"provider": "aws-lambda"` |
| 3 | `aws-oauth-401.png` | The same call without a token returning **401**, which proves OAuth is enforced |
| 4 | `aws-cloudwatch-concurrency.png` | CloudWatch metric `ConcurrentExecutions` / `Invocations` during the load test |
| 5 | `aws-eventbridge-schedule.png` | EventBridge rule `rate(1 hour)` and a snapshot log line in CloudWatch Logs |
| 6 | `azure-function-app.png` | Azure portal: Function App overview listing the 8 functions |
| 7 | `azure-api-response.png` | `GET <AZURE_URL>/insights?city=Bengaluru&code=<key>` returning 200, with `"provider": "azure-functions"` |
| 8 | `azure-401.png` | The same call without a key or token returning **401** |
| 9 | `azure-appinsights-scale.png` | Application Insights *Live Metrics* showing the server/instance count during the load test |
| 10 | `loadtest-terminal.png` | Terminal output of `scripts/run_cloud_benchmarks.sh` |

## Local evidence (already captured)

`local/` holds screenshots taken on 2026-12-06 with the code running in each provider's **official runtime containers** on a workstation, not in the cloud:

| File | Shows |
|---|---|
| `01-local-runtimes-docker.png` | `public.ecr.aws/lambda/python:3.12` and `mcr.microsoft.com/azure-functions/python:4-python3.12` containers running |
| `02-aws-sam-local-api.png` | `sam local start-api`: API Gateway routes mounted and Lambda invocations logged (START/REPORT, billed duration) |
| `03-aws-insights-response.png`, `04-aws-history-response.png` | Lambda responses with `"provider": "aws-lambda"` |
| `05-aws-scheduled-snapshot.png` | SnapshotFunction invoked with an EventBridge scheduled event |
| `06-azure-functions-host.png` | Functions host discovering all 8 functions and their routes |
| `07-azure-auth-401-vs-200.png` | Function-key auth enforced: 401 without the key, 200 with it |
| `08-azure-insights-response.png` | Azure response with `"provider": "azure-functions"` |
| `09-azure-timer-trigger.png` | Timer trigger CRON schedule and a successful execution |
| `10-loadtest-both.png` | Step load test against both runtimes |
| `11-unit-tests.png` | Unit test run |

Limits of local emulation:
- SAM local skips the Cognito JWT authorizer.
- SAM local adds about 2 s of overhead to every invocation, so its latency is not Lambda latency.
- One container per runtime means no scale-out, so elasticity can only be shown in the cloud.
- The AWS run used an x86_64 copy of the template because this host is x86. The deployed template uses arm64.
