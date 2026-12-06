# API documentation

The same REST/JSON contract is served by both clouds. Only the base URL and the credential differ.

| Deployment | Base URL | Credential for protected routes |
|---|---|---|
| AWS | `https://<api-id>.execute-api.<region>.amazonaws.com` | `Authorization: Bearer <Cognito access token>` (OAuth 2.0 client-credentials, scope `climate-api/read`) |
| Azure | `https://<app>.azurewebsites.net/api` | `x-functions-key: <key>` or `?code=<key>`. If you ran `azure/enable_oauth.sh`, also `Authorization: Bearer <Entra ID token>` |
| Local | `http://127.0.0.1:8080` | none |

All responses use the same envelope:

```json
{
  "data": { "...": "endpoint specific" },
  "meta": {
    "provider": "aws-lambda | azure-functions | local",
    "instance_id": "e3b0c44298fc",
    "cold_start": false,
    "invocation_on_instance": 17,
    "instance_age_s": 42.1,
    "region": "ap-south-1",
    "duration_ms": 3.4,
    "version": "1.0.0"
  }
}
```

The `X-Instance-Id` and `X-Cold-Start` response headers repeat the same metadata, which lets the load tester count how many instances the platform started. Errors return `{"data": {"error": "<message>"}, "meta": {...}}` with status 400, 404, 413, 422, 502 or 504.

## Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | public | Liveness check and list of endpoints |
| GET | `/compute?n=200000` | public | CPU-bound benchmark used by the load test. No upstream I/O, so the numbers reflect only the platform |
| GET | `/weather?city=London` or `?lat=..&lon=..` | protected | **Source 1**: live OpenWeatherMap weather plus air quality, with derived indicators |
| GET | `/history?country=India&from=1990&to=2024&series=false` | protected | **Source 2**: historical CO2 and temperature statistics |
| GET | `/countries` | protected | Countries available in the historical dataset |
| GET | `/insights?city=Bengaluru[&country=India]` | protected | Combines **both sources**: live conditions, historical context, a sustainability score and recommendations |
| POST | `/process` | protected | Upload a small dataset (JSON array or CSV, up to 1 MB and 10,000 rows) and get descriptive statistics and trends back |

### GET /weather
Returns `temp_c`, `feels_like_c`, `humidity_pct`, `pressure_hpa`, `wind_ms`, `clouds_pct`, `conditions`, and `air_quality` (`aqi` 1–5, `pm2_5`, `pm10`, `co`, `no2`). The `derived` block holds:
- `heat_index_c`: Rothfusz regression, applied when the temperature is 27 °C or higher
- `dew_point_c`: Magnus formula
- `cooling_degree_c` / `heating_degree_c`: base 18 °C, a proxy for energy demand
- `comfort`: a band from cold to hot
- `wind_power_density_wm2`: ½ρv³

Results are cached per instance for `WEATHER_CACHE_TTL_S` (default 300 s), and `cache` reports `hit` or `miss`. If `OPENWEATHER_API_KEY` is unset, the service falls back to the keyless Open-Meteo API and says so in `source`.

### GET /history
`country` accepts a name, an ISO-3 code or an alias (`usa`, `uk`, `global`). The response contains:
- CO2: first, latest and peak values, `trend_mt_per_year` (least-squares slope), `cagr_last_10y_pct`, and per-capita figures
- global temperature anomaly: `trend_c_per_decade` and the warmest year
- `co2_temperature_correlation` (Pearson)
- `series` (omit it with `series=false`)

### GET /insights
Example: `curl -H "Authorization: Bearer $TOKEN" "$BASE/insights?city=Bengaluru"`

```json
{"data": {
  "location": {"name": "Bengaluru", "lat": 12.97, "lon": 77.59},
  "live_weather": {"temp_c": 28.5, "derived": {"comfort": "warm", "cooling_degree_c": 10.5}},
  "country_history": {"country": "India", "co2": {"latest_per_capita_t": 2.188, "cagr_last_10y_pct": 3.688}},
  "comparison": {"co2_per_capita_vs_world_ratio": 0.462, "global_warming_since_1990_c": 0.74},
  "sustainability_score": {"value": 54.4, "components": {"emissions_level": 76.9, "emissions_trend": 13.1, "air_quality": 60}},
  "recommendations": ["High cooling demand right now: shift flexible loads to off-peak hours."]
}}
```

The score is 0.5 × emissions level (per-capita CO2 against the world average) + 0.3 × emissions trend (10-year CAGR) + 0.2 × air quality (OWM AQI).

### POST /process
```bash
curl -X POST -H "Content-Type: text/csv" --data-binary @my.csv "$BASE/process"
curl -X POST -H "Content-Type: application/json" -d '[{"year":2000,"temp":14.1},{"year":2001,"temp":14.3}]' "$BASE/process"
```
For every numeric column it returns count, min, max, mean, median and stdev. When a `year`/`time` column exists, it also returns the trend and correlation against that column.

## Getting an OAuth 2.0 token

AWS (Cognito, client credentials):
```bash
TOKEN=$(curl -s -u "$CLIENT_ID:$CLIENT_SECRET" -d "grant_type=client_credentials&scope=climate-api/read" \
  "https://<prefix>.auth.<region>.amazoncognito.com/oauth2/token" | jq -r .access_token)
```
Azure (Entra ID, client credentials):
```bash
TOKEN=$(curl -s -d "grant_type=client_credentials&client_id=$CID&client_secret=$CSECRET&scope=api://<app>/.default" \
  "https://login.microsoftonline.com/<tenant>/oauth2/v2.0/token" | jq -r .access_token)
```

## External APIs and data used

| Source | Endpoint / file | Format | Auth | Licence |
|---|---|---|---|---|
| OpenWeatherMap Current Weather | `https://api.openweathermap.org/data/2.5/weather` | REST/JSON | API key (`appid`) from env var | OWM free tier |
| OpenWeatherMap Air Pollution | `https://api.openweathermap.org/data/2.5/air_pollution` | REST/JSON | API key | OWM free tier |
| Open-Meteo (fallback only) | `https://api.open-meteo.com/v1/forecast`, `geocoding-api.open-meteo.com` | REST/JSON | none | CC-BY 4.0 |
| Global Climate Change dataset | `data/global_climate_change.csv`, 1,140 rows, 15 regions, 1950–2025 | CSV | n/a | OWID CO2 (CC-BY 4.0) + NASA GISTEMP v4 (public domain) |
