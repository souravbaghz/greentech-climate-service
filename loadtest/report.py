"""Turn loadtest/results/*.json into a markdown comparison table and charts.

    python loadtest/report.py            # -> loadtest/results/summary.md + docs/*.png
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "loadtest" / "results"


def main():
    runs = [json.loads(p.read_text()) for p in sorted(RES.glob("*.json"))]
    if not runs:
        sys.exit("no results in loadtest/results/")
    lines = ["| Run | Concurrency | Requests | p50 ms | p95 ms | p99 ms | Throughput rps | "
             "Errors % | Instances | Cold starts |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in runs:
        for s in r["stages"]:
            lines.append(f"| {r['name']} | {s['concurrency']} | {s['requests']} | {s['lat_p50_ms']} | "
                         f"{s['lat_p95_ms']} | {s['lat_p99_ms']} | {s['throughput_rps']} | "
                         f"{s['error_rate_pct']} | {s['distinct_instances']} | {s['cold_starts']} |")
    md = "\n".join(lines) + "\n"
    (RES / "summary.md").write_text(md)
    print(md)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed - skipping charts")
        return
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
    for r in runs:
        x = [s["concurrency"] for s in r["stages"]]
        axes[0].plot(x, [s["lat_p95_ms"] for s in r["stages"]], marker="o", label=r["name"])
        axes[1].plot(x, [s["throughput_rps"] for s in r["stages"]], marker="o", label=r["name"])
        axes[2].plot(x, [s["distinct_instances"] for s in r["stages"]], marker="o", label=r["name"])
    for ax, t in zip(axes, ["p95 latency (ms)", "Throughput (req/s)", "Distinct instances"]):
        ax.set_title(t)
        ax.set_xlabel("Concurrent clients")
        ax.grid(alpha=.3)
        ax.legend()
    from matplotlib.ticker import MaxNLocator
    axes[2].set_ylim(bottom=0)
    axes[2].yaxis.set_major_locator(MaxNLocator(integer=True))
    fig.suptitle("GreenTech climate service - step load test")
    fig.tight_layout()
    out = ROOT / "docs" / "loadtest_chart.png"
    fig.savefig(out, dpi=130)
    print(f"chart -> {out}")


if __name__ == "__main__":
    main()
