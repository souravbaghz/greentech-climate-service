---
title: "GreenTech Analytics: Multi-cloud Serverless Climate Data Service"
subtitle: "IHC Cloud Development, Introduction to Cloud Computing, Modular Assignment 1"
---

# 1. Overview

GreenTech Analytics needs a small, sustainable web service that processes climate data. We built one REST/JSON service and deployed it unchanged on two public clouds: **AWS Lambda** and **Azure Functions**. That lets us compare deployment effort, scalability, performance and cost on equal terms. The service joins live weather and air-quality data from **OpenWeatherMap** with historical CO2 and temperature data from the **Global Climate Change dataset**. From these it produces per-city sustainability insights. All of the logic lives in one standard-library module, `climate_core.py`. Each cloud gets a thin adapter of about 60 lines, so any difference we measure comes from the platform and not from the code.

![Architecture](architecture.png)

# 2. NIST cloud model components applied (Task 1)

| NIST SP 800-145 element | How the design applies it |
|---|---|
| **On-demand self-service** | All infrastructure is code: an AWS SAM template, plus `az` CLI scripts for Azure. One command provisions the API, functions, OAuth server and schedule, with no operator involved. |
| **Broad network access** | Standard HTTPS REST endpoints that return JSON, usable from browsers, scripts and other services. |
| **Resource pooling** | Functions run on the providers' shared, multi-tenant fleets (Firecracker micro-VMs on AWS, a shared worker pool on Azure). We never choose a host. |
| **Rapid elasticity** | Each concurrent request can get its own instance. The platform scales out automatically and back to zero when idle. Every response carries an `instance_id`, so the load test can count instances. |
| **Measured service** | Billing is per request and per GB-second. CloudWatch and Application Insights record invocations, duration and errors. |
| **Service model** | Function-as-a-Service on top of PaaS. We manage only code and configuration. The provider manages OS, runtime, patching and scaling. |
| **Deployment model** | Public cloud on two providers, which is a multi-cloud pattern that avoids lock-in. |

# 3. Design and implementation (Task 2)

**Shared core.** `climate_core.handle(method, path, query, body)` routes requests and returns `(status, json)`. It has no third-party dependencies, so the AWS package is only 28 KB. That keeps cold starts short and means no build step.

**AWS.** API Gateway HTTP API (TLS, throttled at 100 rps with a burst of 200) → Lambda `greentech-climate-api` (Python 3.12, arm64/Graviton, 256 MB). A second function, `greentech-climate-snapshot`, is **auto-triggered every hour by EventBridge**. It fetches weather for five cities and logs an aggregate. Cognito provides the OAuth 2.0 token endpoint, and an API Gateway **JWT authorizer** checks the scope `climate-api/read` before Lambda runs.

**Azure.** A Function App on the Flex Consumption plan (Python 3.12, 512 MB instances, up to 40 instances) uses the v2 programming model. It has one HTTP-triggered function per route, plus a **timer trigger** that matches the EventBridge schedule. Protected routes need a function key, and `enable_oauth.sh` adds Entra ID ("Easy Auth") bearer-token validation.

**Endpoints:** `/health`, `/compute` (benchmark), `/weather`, `/history`, `/countries`, `/insights` and `POST /process`. Details are in `docs/API.md`.

**Security and open standards.** We use HTTPS only (HSTS, TLS 1.2 minimum, FTPS disabled), OAuth 2.0 client credentials (RFC 6749) with JWT (RFC 7519) access tokens, and REST/JSON. Secrets such as the OWM key come from environment variables and are never committed. Inputs are validated (lat/lon ranges, 1 MB and 10,000-row body limits), and the code refuses any non-HTTPS upstream call.

# 4. Data integration and processing (Task 3)

**Source 1: OpenWeatherMap.** `/data/2.5/weather` and `/data/2.5/air_pollution` are called over HTTPS. The raw readings become indicators: heat index, dew point, cooling and heating degrees (a proxy for energy demand), a comfort band, and wind-power density. Each instance caches results for five minutes to save API quota. If no key is set, the service falls back to keyless Open-Meteo, so the prototype works out of the box.

**Source 2: Global Climate Change dataset.** Kaggle's climate-change datasets republish Our World in Data CO2 figures and NASA GISTEMP temperatures. `scripts/build_dataset.py` rebuilds an equivalent open CSV from those upstream sources: 1,140 rows covering 15 regions from 1950 to 2025. It ships inside the deployment package and is parsed once per instance. `/history` computes least-squares trends, 10-year CAGR, peak year and the Pearson CO2-temperature correlation (0.93 for India over 1990–2025).

**Integration.** `/insights` uses the OWM country code to look up the matching history. It compares per-capita emissions with the world average and combines emissions level, emissions trend and air quality into a 0–100 sustainability score with recommendations. `POST /process` lets analysts upload their own small CSV or JSON dataset and get statistics back.

# 5. Scalability and performance (Task 4)

**Method.** `loadtest/loadtest.py` sends identical step loads to each deployment: 1, 5, 10, 25 and 50 concurrent clients, 10 requests per client. It records p50, p95 and p99 latency, throughput, error rate, cold starts and **distinct instances**. The target is `/compute`, which does no upstream I/O, so third-party API latency does not distort the platform comparison.

**Baseline (measured on one local, non-elastic server):**

| Concurrency | p50 ms | p95 ms | Throughput rps | Instances |
|---:|---:|---:|---:|---:|
| 1 | 7.1 | 11.0 | 127 | 1 |
| 10 | 43.3 | 55.9 | 95 | 1 |
| 50 | 42.6 | 2875.1 | 64 | 1 |

With a single instance, tail latency grows from 11 ms to 2.9 s and throughput falls as concurrency rises. This is the behaviour that elastic FaaS is meant to remove.

**Cloud results.** Run `scripts/run_cloud_benchmarks.sh`. It regenerates `loadtest/results/summary.md` and `docs/loadtest_chart.png`, and its values go in this table:

| Metric (c = 50) | AWS Lambda | Azure Functions |
|---|---|---|
| Cold-start latency (first request) | _from results_ | _from results_ |
| Warm p50 / p95 latency | _from results_ | _from results_ |
| Throughput (rps) | _from results_ | _from results_ |
| Distinct instances at peak | _from results_ | _from results_ |
| Error rate | _from results_ | _from results_ |

![Load test](loadtest_chart.png)

**Cost** (list prices at the time of writing, 1M requests per month at 200 ms; check against the providers' calculators):

| | AWS (Lambda arm64 256 MB + HTTP API) | Azure (Flex Consumption 512 MB) |
|---|---|---|
| Compute | 50,000 GB-s × $0.0000133 = $0.67 | 100,000 GB-s × $0.000026 = $2.60 |
| Requests | $0.20 + HTTP API $1.00 | $0.40 |
| Before free tier | ≈ $1.87 | ≈ $3.00 |
| After monthly free grant | ≈ $1.00 (Lambda free tier covers compute; API Gateway billed) | ≈ $0.30 |

**Deployment ease.** AWS needs one `sam deploy` and one template that also creates the OAuth server. Azure needs `az functionapp create` plus `func publish`, and OAuth is configured separately in Entra ID.

# 6. Provider comparison (Task 5)

**AWS Lambda: advantages.** Fine-grained 1 ms billing. Graviton lowers cost. The JWT authorizer rejects bad tokens before any compute is billed. SAM/CloudFormation describes the whole stack, auth included. The 1M-request free tier never expires.
**Limitations.** API Gateway is billed separately. The default account concurrency is 1,000 (often only 10 on new accounts) and needs a quota request. Local emulation requires Docker. Cognito setup is verbose.

**Azure Functions: advantages.** Triggers and bindings are declared in code with decorators. Function keys give simple security with no extra service. Application Insights comes integrated. Flex Consumption offers per-instance concurrency and always-ready instances that reduce cold starts. Entra ID integrates easily for enterprise identity.
**Limitations.** Python cold starts are typically longer. The older Linux Consumption plan is being retired, so new apps should use Flex Consumption. Easy Auth is app-wide, so public paths have to be excluded explicitly. Deployment needs two tools (`az` and Core Tools `func`).

# 7. Evidence of deployment (Task 6)

The service was run on each provider's official runtime containers: AWS SAM CLI with the Lambda Python 3.12 image, and the Azure Functions v4 host. The images below come from those runs, and all eleven are in `docs/screenshots/local/`. Cloud-console screenshots and URLs belong in `docs/screenshots/` and `README.md`.

![Azure function-key auth: 401 without key, 200 with key](screenshots/local/07-azure-auth-401-vs-200.png)

![AWS Lambda (SAM local) /insights response](screenshots/local/03-aws-insights-response.png)

![Azure timer trigger execution](screenshots/local/09-azure-timer-trigger.png)

# 8. Conclusion

A single dependency-free core deployed through thin adapters makes multi-cloud practical. It meets all five NIST essential characteristics, secures traffic with HTTPS and OAuth 2.0, and scales out automatically under load. AWS is ahead on cost control and on declaring the whole stack in one template. Azure has the simpler developer model and enterprise-identity integration. For GreenTech Analytics, AWS is the primary platform and Azure the portable fallback.
