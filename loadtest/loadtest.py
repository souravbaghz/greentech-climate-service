"""Step-load test that measures latency, throughput, errors, cold starts and the
number of distinct function instances (= horizontal scale-out / elasticity).

Examples
  # local
  python loadtest/loadtest.py --name local --url http://127.0.0.1:8080/compute?n=50000
  # AWS (public benchmark endpoint)
  python loadtest/loadtest.py --name aws --url https://<id>.execute-api.ap-south-1.amazonaws.com/compute?n=200000
  # Azure protected endpoint with a function key
  python loadtest/loadtest.py --name azure --url "https://<app>.azurewebsites.net/api/history?country=India&series=false" \
      --header "x-functions-key: $AZ_KEY"
  # Any protected endpoint with an OAuth 2.0 client-credentials token
  python loadtest/loadtest.py --name aws-oauth --url https://.../insights?city=London \
      --token-url https://<prefix>.auth.<region>.amazoncognito.com/oauth2/token \
      --client-id $CID --client-secret $CSECRET --scope climate-api/read

Results are written to loadtest/results/<name>.json (stdlib only).
"""
import argparse
import base64
import json
import os
import statistics
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def oauth_token(token_url, client_id, client_secret, scope=None):
    """OAuth 2.0 client-credentials grant (RFC 6749 s4.4)."""
    data = {"grant_type": "client_credentials"}
    if scope:
        data["scope"] = scope
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    req = urllib.request.Request(token_url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Authorization": f"Basic {basic}",
                                          "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["access_token"]


def one_request(url, headers):
    t0 = time.perf_counter()
    inst = cold = None
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read()
            status = r.status
            inst = r.headers.get("X-Instance-Id")
            cold = r.headers.get("X-Cold-Start")
            if inst is None:
                try:
                    m = json.loads(body)["meta"]
                    inst, cold = m["instance_id"], str(m["cold_start"]).lower()
                except Exception:
                    pass
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception:
        status = 0
    return {"ms": (time.perf_counter() - t0) * 1000, "status": status,
            "instance": inst, "cold": cold == "true"}


def pct(vals, p):
    if not vals:
        return None
    vals = sorted(vals)
    k = (len(vals) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(vals) - 1)
    return round(vals[f] + (vals[c] - vals[f]) * (k - f), 1)


def run_stage(url, headers, concurrency, requests):
    results, lock = [], threading.Lock()

    def worker(_):
        r = one_request(url, headers)
        with lock:
            results.append(r)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        list(ex.map(worker, range(requests)))
    wall = time.perf_counter() - t0
    ok = [r["ms"] for r in results if 200 <= r["status"] < 300]
    return {
        "concurrency": concurrency, "requests": requests,
        "success": len(ok), "errors": requests - len(ok),
        "error_rate_pct": round(100 * (requests - len(ok)) / requests, 2),
        "throughput_rps": round(requests / wall, 2),
        "lat_min_ms": round(min(ok), 1) if ok else None,
        "lat_avg_ms": round(statistics.fmean(ok), 1) if ok else None,
        "lat_p50_ms": pct(ok, 50), "lat_p95_ms": pct(ok, 95), "lat_p99_ms": pct(ok, 99),
        "lat_max_ms": round(max(ok), 1) if ok else None,
        "distinct_instances": len({r["instance"] for r in results if r["instance"]}),
        "cold_starts": sum(1 for r in results if r["cold"]),
        "cold_start_latencies_ms": [round(r["ms"], 1) for r in results if r["cold"]][:20],
        "status_codes": {str(s): sum(1 for r in results if r["status"] == s)
                         for s in sorted({r["status"] for r in results})},
        "wall_s": round(wall, 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="label, e.g. aws / azure / local")
    ap.add_argument("--url", required=True)
    ap.add_argument("--stages", default="1,5,10,25,50", help="comma-separated concurrency levels")
    ap.add_argument("--per-worker", type=int, default=10, help="requests per worker per stage")
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between stages")
    ap.add_argument("--header", action="append", default=[], help="'Name: value' (repeatable)")
    ap.add_argument("--token-url")
    ap.add_argument("--client-id", default=os.environ.get("OAUTH_CLIENT_ID"))
    ap.add_argument("--client-secret", default=os.environ.get("OAUTH_CLIENT_SECRET"))
    ap.add_argument("--scope")
    a = ap.parse_args()

    if not a.url.startswith("https://") and "127.0.0.1" not in a.url and "localhost" not in a.url:
        raise SystemExit("Refusing plain-HTTP URL for a remote host - use HTTPS")
    headers = {"User-Agent": "greentech-loadtest/1.0"}
    for h in a.header:
        k, v = h.split(":", 1)
        headers[k.strip()] = v.strip()
    if a.token_url:
        headers["Authorization"] = "Bearer " + oauth_token(a.token_url, a.client_id,
                                                           a.client_secret, a.scope)

    stages = []
    for c in [int(s) for s in a.stages.split(",")]:
        n = c * a.per_worker
        print(f"[{a.name}] concurrency={c:<3} requests={n} ...", end=" ", flush=True)
        s = run_stage(a.url, headers, c, n)
        stages.append(s)
        print(f"p50={s['lat_p50_ms']}ms p95={s['lat_p95_ms']}ms rps={s['throughput_rps']} "
              f"err={s['error_rate_pct']}% instances={s['distinct_instances']} cold={s['cold_starts']}")
        time.sleep(a.pause)

    RESULTS.mkdir(exist_ok=True)
    out = {"name": a.name, "url": urllib.parse.urlsplit(a.url)._replace(query="").geturl(),
           "endpoint_query": urllib.parse.urlsplit(a.url).query,
           "run_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "stages": stages}
    path = RESULTS / f"{a.name}.json"
    path.write_text(json.dumps(out, indent=2))
    print(f"saved {path}")


if __name__ == "__main__":
    main()
