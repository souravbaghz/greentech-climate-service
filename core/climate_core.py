"""GreenTech Analytics - provider-agnostic climate processing core.

This module is shared, byte-for-byte, by the AWS Lambda and Azure Functions
adapters.  It only uses the Python standard library so that the deployment
package stays tiny (fast cold starts, no build step) on both clouds.

Data sources
  1. OpenWeatherMap REST API (live weather + air quality)      -> fetch_live_weather()
  2. Global Climate Change dataset (historical CO2 + temp)     -> load_history()

Every public function returns plain dicts that serialise straight to JSON.
"""
from __future__ import annotations

import csv
import json
import math
import os
import platform
import socket
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from functools import lru_cache
from pathlib import Path

VERSION = "1.0.0"

# --------------------------------------------------------------------------- #
# Instance identity: lets the load tester count how many parallel instances    #
# the platform spun up (elasticity) and detect cold starts.                    #
# --------------------------------------------------------------------------- #
INSTANCE_ID = uuid.uuid4().hex[:12]
_BOOT_TS = time.time()
_invocations = 0

OWM_BASE = "https://api.openweathermap.org"
OPEN_METEO_BASE = "https://api.open-meteo.com/v1/forecast"
HTTP_TIMEOUT = float(os.environ.get("HTTP_TIMEOUT_S", "5"))
WEATHER_CACHE_TTL = int(os.environ.get("WEATHER_CACHE_TTL_S", "300"))
_HERE = Path(__file__).resolve().parent
DATA_FILE = Path(os.environ.get("CLIMATE_DATA_FILE") or next(
    (p for p in (_HERE / "data" / "global_climate_change.csv",          # deployed package
                 _HERE.parent / "data" / "global_climate_change.csv")    # repo layout
     if p.exists()), _HERE / "data" / "global_climate_change.csv"))


class ApiError(Exception):
    """Error that maps to an HTTP status code in the adapters."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def runtime_info(provider: str) -> dict:
    """Metadata attached to every response (used for scalability evidence)."""
    global _invocations
    _invocations += 1
    return {
        "provider": provider,
        "instance_id": INSTANCE_ID,
        "cold_start": _invocations == 1,
        "invocation_on_instance": _invocations,
        "instance_age_s": round(time.time() - _BOOT_TS, 3),
        "region": os.environ.get("AWS_REGION") or os.environ.get("REGION_NAME")
        or os.environ.get("LOCATION", "local"),
        "python": platform.python_version(),
        "host": socket.gethostname()[:32],
        "version": VERSION,
    }


# --------------------------------------------------------------------------- #
# HTTP helper (HTTPS only - secure communication requirement)                  #
# --------------------------------------------------------------------------- #
def _get_json(url: str, params: dict) -> dict:
    if not url.startswith("https://"):
        raise ApiError(500, "Refusing non-HTTPS upstream call")
    full = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full, headers={"User-Agent": "greentech-climate-service/1.0",
                                                "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ApiError(404, "Location not found by weather provider") from e
        if e.code == 401:
            raise ApiError(502, "Weather provider rejected the API key") from e
        raise ApiError(502, f"Weather provider error HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, socket.timeout) as e:
        raise ApiError(504, f"Weather provider unreachable: {e}") from e


# --------------------------------------------------------------------------- #
# Source 1: OpenWeatherMap (live)                                             #
# --------------------------------------------------------------------------- #
_weather_cache: dict[str, tuple[float, dict]] = {}


def _owm_key() -> str | None:
    return os.environ.get("OPENWEATHER_API_KEY") or None


def _from_openweathermap(city: str | None, lat: float | None, lon: float | None, key: str) -> dict:
    params = {"appid": key, "units": "metric"}
    if city:
        params["q"] = city
    else:
        params.update(lat=lat, lon=lon)
    w = _get_json(f"{OWM_BASE}/data/2.5/weather", params)
    lat, lon = w["coord"]["lat"], w["coord"]["lon"]
    air = None
    try:
        a = _get_json(f"{OWM_BASE}/data/2.5/air_pollution", {"lat": lat, "lon": lon, "appid": key})
        item = a["list"][0]
        air = {"aqi": item["main"]["aqi"],              # 1 (good) .. 5 (very poor)
               "pm2_5": item["components"].get("pm2_5"),
               "pm10": item["components"].get("pm10"),
               "co": item["components"].get("co"),
               "no2": item["components"].get("no2")}
    except ApiError:
        pass  # air quality is optional enrichment
    return {
        "source": "openweathermap",
        "location": {"name": w.get("name") or city, "country": w.get("sys", {}).get("country"),
                     "lat": lat, "lon": lon},
        "observed_at": w.get("dt"),
        "temp_c": w["main"]["temp"],
        "feels_like_c": w["main"].get("feels_like"),
        "humidity_pct": w["main"].get("humidity"),
        "pressure_hpa": w["main"].get("pressure"),
        "wind_ms": w.get("wind", {}).get("speed"),
        "clouds_pct": w.get("clouds", {}).get("all"),
        "conditions": (w.get("weather") or [{}])[0].get("description"),
        "air_quality": air,
    }


def _from_open_meteo(city: str | None, lat: float | None, lon: float | None) -> dict:
    """Keyless fallback so the prototype works before an OWM key is configured."""
    name, cc = city, None
    if city:
        g = _get_json("https://geocoding-api.open-meteo.com/v1/search", {"name": city, "count": 1})
        if not g.get("results"):
            raise ApiError(404, f"City '{city}' not found")
        r = g["results"][0]
        lat, lon, name, cc = r["latitude"], r["longitude"], r["name"], r.get("country_code")
    w = _get_json(OPEN_METEO_BASE, {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "surface_pressure,wind_speed_10m,cloud_cover",
        "wind_speed_unit": "ms", "timeformat": "unixtime"})
    c = w["current"]
    return {
        "source": "open-meteo (fallback: OPENWEATHER_API_KEY not set)",
        "location": {"name": name, "country": cc, "lat": lat, "lon": lon},
        "observed_at": c.get("time"),
        "temp_c": c["temperature_2m"],
        "feels_like_c": c.get("apparent_temperature"),
        "humidity_pct": c.get("relative_humidity_2m"),
        "pressure_hpa": c.get("surface_pressure"),
        "wind_ms": c.get("wind_speed_10m"),
        "clouds_pct": c.get("cloud_cover"),
        "conditions": None,
        "air_quality": None,
    }


def fetch_live_weather(city: str | None = None, lat=None, lon=None) -> dict:
    if not city and (lat is None or lon is None):
        raise ApiError(400, "Provide ?city=<name> or ?lat=<lat>&lon=<lon>")
    if lat is not None:
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            raise ApiError(400, "lat/lon must be numbers")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ApiError(400, "lat/lon out of range")
    if city and len(city) > 80:
        raise ApiError(400, "city name too long")

    cache_key = f"{city or ''}|{lat}|{lon}".lower()
    hit = _weather_cache.get(cache_key)
    if hit and time.time() - hit[0] < WEATHER_CACHE_TTL:
        return {**hit[1], "cache": "hit"}

    key = _owm_key()
    data = _from_openweathermap(city, lat, lon, key) if key else _from_open_meteo(city, lat, lon)
    data["derived"] = _derive_weather_metrics(data)
    _weather_cache[cache_key] = (time.time(), data)
    return {**data, "cache": "miss"}


def _derive_weather_metrics(w: dict) -> dict:
    """Processing step: turn raw readings into sustainability-relevant indicators."""
    t, rh = w["temp_c"], w.get("humidity_pct") or 0
    # Heat index (Rothfusz regression, valid when T >= 27C) - converted via F
    hi = t
    if t >= 27 and rh:
        f = t * 9 / 5 + 32
        hi_f = (-42.379 + 2.04901523 * f + 10.14333127 * rh - .22475541 * f * rh
                - .00683783 * f * f - .05481717 * rh * rh + .00122874 * f * f * rh
                + .00085282 * f * rh * rh - .00000199 * f * f * rh * rh)
        hi = (hi_f - 32) * 5 / 9
    # Dew point (Magnus formula)
    dew = None
    if rh:
        a, b = 17.62, 243.12
        g = math.log(rh / 100) + a * t / (b + t)
        dew = b * g / (a - g)
    # Cooling / heating degree-day contribution (base 18C) - energy demand proxy
    cdd = max(0.0, t - 18.0)
    hdd = max(0.0, 18.0 - t)
    comfort = ("hot" if hi >= 32 else "warm" if hi >= 26 else "comfortable" if hi >= 18
               else "cool" if hi >= 8 else "cold")
    wind = w.get("wind_ms") or 0
    return {
        "heat_index_c": round(hi, 2),
        "dew_point_c": round(dew, 2) if dew is not None else None,
        "cooling_degree_c": round(cdd, 2),
        "heating_degree_c": round(hdd, 2),
        "comfort": comfort,
        # rough wind-power density at 10 m, W/m^2 (0.5 * rho * v^3)
        "wind_power_density_wm2": round(0.5 * 1.225 * wind ** 3, 2),
    }


# --------------------------------------------------------------------------- #
# Source 2: Global Climate Change dataset (historical)                        #
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def load_history() -> tuple[dict, ...]:
    """Loaded once per instance (warm invocations reuse it)."""
    rows = []
    with open(DATA_FILE, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "year": int(r["year"]),
                "country": r["country"],
                "iso_code": r["iso_code"],
                "co2_mt": float(r["co2_mt"]),
                "co2_per_capita_t": float(r["co2_per_capita_t"]),
                "population": int(r["population"]) if r["population"] else None,
                "global_temp_anomaly_c": float(r["global_temp_anomaly_c"]),
            })
    return tuple(rows)


def list_countries() -> list[str]:
    return sorted({r["country"] for r in load_history()})


def _linreg(xs, ys):
    n = len(xs)
    if n < 2:
        return 0.0, ys[0] if ys else 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return slope, my - slope * mx


def _pearson(xs, ys):
    if len(xs) < 3:
        return None
    try:
        return statistics.correlation(xs, ys)
    except statistics.StatisticsError:
        return None


def _resolve_country(country: str) -> str:
    lookup = {c.lower(): c for c in list_countries()}
    iso = {r["iso_code"].lower(): r["country"] for r in load_history()}
    key = (country or "World").strip().lower()
    aliases = {"usa": "united states", "us": "united states", "uk": "united kingdom",
               "global": "world"}
    key = aliases.get(key, key)
    if key in lookup:
        return lookup[key]
    if key in iso:
        return iso[key]
    raise ApiError(404, f"Country '{country}' not in dataset. Available: {', '.join(list_countries())}")


def historical_summary(country: str = "World", start: int | None = None, end: int | None = None) -> dict:
    name = _resolve_country(country)
    try:
        start = int(start) if start not in (None, "") else None
        end = int(end) if end not in (None, "") else None
    except ValueError:
        raise ApiError(400, "from/to must be years")
    rows = [r for r in load_history() if r["country"] == name
            and (start is None or r["year"] >= start) and (end is None or r["year"] <= end)]
    if len(rows) < 2:
        raise ApiError(404, "Not enough data in the requested year range")
    years = [r["year"] for r in rows]
    co2 = [r["co2_mt"] for r in rows]
    pc = [r["co2_per_capita_t"] for r in rows]
    temp = [r["global_temp_anomaly_c"] for r in rows]
    co2_slope, _ = _linreg(years, co2)
    t_slope, _ = _linreg(years, temp)
    first, last = rows[0], rows[-1]
    peak = max(rows, key=lambda r: r["co2_mt"])
    return {
        "country": name,
        "years": {"from": first["year"], "to": last["year"], "count": len(rows)},
        "co2": {
            "first_mt": first["co2_mt"], "latest_mt": last["co2_mt"],
            "change_pct": round((last["co2_mt"] / first["co2_mt"] - 1) * 100, 2) if first["co2_mt"] else None,
            "peak_year": peak["year"], "peak_mt": peak["co2_mt"],
            "trend_mt_per_year": round(co2_slope, 3),
            "latest_per_capita_t": last["co2_per_capita_t"],
            "mean_per_capita_t": round(statistics.fmean(pc), 3),
            "cagr_last_10y_pct": _cagr(rows, 10),
        },
        "global_temperature_anomaly": {
            "first_c": first["global_temp_anomaly_c"], "latest_c": last["global_temp_anomaly_c"],
            "trend_c_per_decade": round(t_slope * 10, 4),
            "warmest_year": max(rows, key=lambda r: r["global_temp_anomaly_c"])["year"],
        },
        "co2_temperature_correlation": _round(_pearson(co2, temp), 4),
        "series": [{"year": r["year"], "co2_mt": r["co2_mt"],
                    "temp_anomaly_c": r["global_temp_anomaly_c"]} for r in rows],
    }


def _cagr(rows, n):
    if len(rows) <= n:
        return None
    a, b = rows[-n - 1]["co2_mt"], rows[-1]["co2_mt"]
    return round(((b / a) ** (1 / n) - 1) * 100, 3) if a > 0 else None


def _round(v, d):
    return round(v, d) if isinstance(v, float) else v


# --------------------------------------------------------------------------- #
# Combined insight: integrates BOTH data sources                              #
# --------------------------------------------------------------------------- #
COUNTRY_CODES = {"IN": "India", "CN": "China", "US": "United States", "GB": "United Kingdom",
                 "DE": "Germany", "FR": "France", "JP": "Japan", "BR": "Brazil", "RU": "Russia",
                 "AU": "Australia", "CA": "Canada", "ZA": "South Africa", "ID": "Indonesia",
                 "NG": "Nigeria"}


def climate_insight(city: str | None = None, country: str | None = None, lat=None, lon=None) -> dict:
    live = fetch_live_weather(city, lat, lon)
    if not country:
        country = COUNTRY_CODES.get((live["location"].get("country") or "").upper(), "World")
    hist = historical_summary(country, start=1990)
    world = historical_summary("World", start=1990)
    pc, world_pc = hist["co2"]["latest_per_capita_t"], world["co2"]["latest_per_capita_t"]

    # Simple, transparent 0-100 sustainability score (higher = better)
    emissions_score = max(0.0, 100 - 100 * pc / (2 * world_pc)) if world_pc else 50
    trend = hist["co2"]["cagr_last_10y_pct"] or 0
    trend_score = max(0.0, min(100.0, 50 - 10 * trend))
    aq = (live.get("air_quality") or {}).get("aqi")
    air_score = {1: 100, 2: 80, 3: 55, 4: 30, 5: 10}.get(aq, 60)
    score = round(0.5 * emissions_score + 0.3 * trend_score + 0.2 * air_score, 1)

    recs = []
    d = live["derived"]
    if d["cooling_degree_c"] > 6:
        recs.append("High cooling demand right now: shift flexible loads to off-peak hours.")
    if d["heating_degree_c"] > 10:
        recs.append("High heating demand: prioritise insulation / heat-pump efficiency.")
    if d["wind_power_density_wm2"] > 100:
        recs.append("Strong wind resource at this moment: good window for wind generation.")
    if pc > world_pc:
        recs.append(f"{hist['country']} emits {pc:.2f} t CO2/person vs world {world_pc:.2f} t: "
                    "decarbonisation has above-average impact here.")
    if trend > 0:
        recs.append(f"Emissions still growing ({trend:.2f}%/yr over last decade).")
    elif trend < 0:
        recs.append(f"Emissions falling ({trend:.2f}%/yr over last decade) - keep the trend.")
    if aq and aq >= 4:
        recs.append("Poor air quality: limit outdoor activity, check local advisories.")

    return {
        "location": live["location"],
        "live_weather": {k: live[k] for k in ("source", "temp_c", "humidity_pct", "wind_ms",
                                              "conditions", "air_quality", "derived", "cache")},
        "country_history": {k: hist[k] for k in ("country", "years", "co2",
                                                 "global_temperature_anomaly",
                                                 "co2_temperature_correlation")},
        "comparison": {
            "co2_per_capita_vs_world_ratio": round(pc / world_pc, 3) if world_pc else None,
            "global_warming_since_1990_c": round(world["global_temperature_anomaly"]["latest_c"]
                                                 - world["global_temperature_anomaly"]["first_c"], 2),
        },
        "sustainability_score": {"value": score, "scale": "0-100, higher is better",
                                 "components": {"emissions_level": round(emissions_score, 1),
                                                "emissions_trend": round(trend_score, 1),
                                                "air_quality": air_score}},
        "recommendations": recs,
    }


# --------------------------------------------------------------------------- #
# Generic "process a small dataset" endpoint (POST)                           #
# --------------------------------------------------------------------------- #
MAX_ROWS = 10_000


def process_dataset(body: str | bytes, content_type: str = "application/json") -> dict:
    """Accepts a small climate dataset (JSON array of objects or CSV) and returns
    descriptive statistics + linear trend per numeric column."""
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    if not body or len(body) > 1_000_000:
        raise ApiError(413 if body else 400, "Body must be 1 byte - 1 MB")
    ct = (content_type or "").lower()
    try:
        if "csv" in ct:
            rows = list(csv.DictReader(body.splitlines()))
        else:
            parsed = json.loads(body)
            rows = parsed.get("rows", parsed) if isinstance(parsed, dict) else parsed
    except (json.JSONDecodeError, csv.Error) as e:
        raise ApiError(400, f"Could not parse body: {e}")
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        raise ApiError(400, "Expected a non-empty array of objects (or CSV with header)")
    if len(rows) > MAX_ROWS:
        raise ApiError(413, f"At most {MAX_ROWS} rows")

    cols: dict[str, list[float]] = {}
    for r in rows:
        for k, v in r.items():
            try:
                fv = float(v)
                if math.isfinite(fv):
                    cols.setdefault(k, []).append(fv)
            except (TypeError, ValueError):
                pass
    if not cols:
        raise ApiError(422, "No numeric columns found")

    x_col = next((c for c in ("year", "time", "timestamp", "t") if c in cols), None)
    stats = {}
    for name, vals in cols.items():
        s = {"count": len(vals), "min": min(vals), "max": max(vals),
             "mean": round(statistics.fmean(vals), 4),
             "median": statistics.median(vals),
             "stdev": round(statistics.stdev(vals), 4) if len(vals) > 1 else 0.0}
        if x_col and name != x_col and len(cols[x_col]) == len(vals):
            slope, _ = _linreg(cols[x_col], vals)
            s[f"trend_per_{x_col}"] = round(slope, 6)
            s[f"correlation_with_{x_col}"] = _round(_pearson(cols[x_col], vals), 4)
        stats[name] = s
    return {"rows": len(rows), "numeric_columns": len(cols), "index_column": x_col, "stats": stats}


# --------------------------------------------------------------------------- #
# Scheduled (auto-triggered) job                                              #
# --------------------------------------------------------------------------- #
def scheduled_snapshot(cities: list[str] | None = None) -> dict:
    cities = cities or [c.strip() for c in os.environ.get(
        "SNAPSHOT_CITIES", "Bengaluru,London,New York,Tokyo,Sydney").split(",") if c.strip()]
    out, t0 = [], time.perf_counter()
    for c in cities:
        try:
            w = fetch_live_weather(c)
            out.append({"city": c, "temp_c": w["temp_c"], "comfort": w["derived"]["comfort"],
                        "cooling_degree_c": w["derived"]["cooling_degree_c"]})
        except ApiError as e:
            out.append({"city": c, "error": e.message})
    temps = [o["temp_c"] for o in out if "temp_c" in o]
    return {"taken_at": int(time.time()), "cities": out,
            "mean_temp_c": round(statistics.fmean(temps), 2) if temps else None,
            "duration_ms": round((time.perf_counter() - t0) * 1000, 1)}


# --------------------------------------------------------------------------- #
# Router shared by both adapters                                              #
# --------------------------------------------------------------------------- #
def handle(method: str, path: str, query: dict, body=None, content_type: str = "",
           provider: str = "local") -> tuple[int, dict]:
    """Return (status, json_body).  Adapters translate this to their HTTP model."""
    t0 = time.perf_counter()
    meta = runtime_info(provider)
    path = "/" + path.strip("/").removeprefix("api/").strip("/")
    q = {k: (v[0] if isinstance(v, list) else v) for k, v in (query or {}).items()}
    try:
        if method == "GET" and path in ("/", "/health"):
            data = {"status": "ok", "service": "greentech-climate-service",
                    "endpoints": ["/health", "/weather", "/history", "/countries",
                                  "/insights", "POST /process"]}
        elif method == "GET" and path == "/weather":
            data = fetch_live_weather(q.get("city"), q.get("lat"), q.get("lon"))
        elif method == "GET" and path == "/history":
            data = historical_summary(q.get("country", "World"), q.get("from"), q.get("to"))
            if q.get("series", "true").lower() == "false":
                data.pop("series")
        elif method == "GET" and path == "/countries":
            data = {"countries": list_countries()}
        elif method == "GET" and path == "/insights":
            data = climate_insight(q.get("city"), q.get("country"), q.get("lat"), q.get("lon"))
        elif method == "POST" and path == "/process":
            data = process_dataset(body or "", content_type)
        elif method == "GET" and path == "/compute":
            # CPU-bound benchmark endpoint used by the load test (no upstream I/O)
            n = min(int(q.get("n", 200000)), 2_000_000)
            acc = 0.0
            for i in range(1, n):
                acc += math.sqrt(i) * math.sin(i)
            data = {"n": n, "result": round(acc, 4)}
        else:
            raise ApiError(404, f"No route for {method} {path}")
        status = 200
    except ApiError as e:
        status, data = e.status, {"error": e.message}
    except Exception as e:  # pragma: no cover - last-resort guard
        status, data = 500, {"error": f"Internal error: {type(e).__name__}"}
    meta["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return status, {"data": data, "meta": meta}
