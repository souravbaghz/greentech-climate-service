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
