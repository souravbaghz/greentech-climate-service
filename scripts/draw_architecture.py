"""Render docs/architecture.png and docs/architecture.svg (matplotlib)."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(__file__).resolve().parent.parent / "docs"
fig, ax = plt.subplots(figsize=(15, 9.2))
ax.set_xlim(0, 150); ax.set_ylim(0, 92); ax.axis("off")


def box(x, y, w, h, title, sub="", fc="#ffffff", ec="#333333", fs=10, bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                fc=fc, ec=ec, lw=1.4))
    ax.text(x + w / 2, y + h / 2 + (1.6 if sub else 0), title, ha="center", va="center",
            fontsize=fs, weight="bold" if bold else "normal")
    if sub:
        ax.text(x + w / 2, y + h / 2 - 2.0, sub, ha="center", va="center", fontsize=7.8, color="#333")


def group(x, y, w, h, label, fc, ec):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=2",
                                fc=fc, ec=ec, lw=1.8, ls="--"))
    ax.text(x + 1.5, y + h - 2.2, label, fontsize=11, weight="bold", color=ec, va="top")


def arrow(x1, y1, x2, y2, label="", color="#444", ls="-", lx=0, ly=1.3):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=13,
                                 color=color, lw=1.4, ls=ls))
    if label:
        ax.text((x1 + x2) / 2 + lx, (y1 + y2) / 2 + ly, label, fontsize=7.6, ha="center",
                color=color, bbox=dict(fc="white", ec="none", pad=0.6))


ax.text(75, 89.5, "GreenTech Analytics - Multi-cloud Serverless Climate Service (NIST SP 800-145 mapping)",
        ha="center", fontsize=13.5, weight="bold")

# consumers
box(2, 40, 18, 12, "API consumers", "browser / scripts /\nload tester", fc="#eef2ff", ec="#4f46e5")
box(2, 22, 18, 11, "OAuth 2.0 client", "client_credentials\ngrant", fc="#eef2ff", ec="#4f46e5")

# AWS group
group(28, 49, 70, 36, "AWS  (Public cloud, FaaS/PaaS)", "#fff7ed", "#ea580c")
box(31, 66, 19, 11, "API Gateway", "HTTP API, TLS 1.2+\nthrottle 100 rps / 200 burst", fc="#ffedd5", ec="#ea580c")
box(31, 52, 19, 10, "Cognito", "OAuth2 token endpoint\nJWT authorizer", fc="#ffedd5", ec="#ea580c")
box(56, 66, 20, 11, "Lambda: climate-api", "python3.12 arm64 256 MB\nauto-scales per request", fc="#ffedd5", ec="#ea580c")
box(56, 52, 20, 10, "Lambda: snapshot", "EventBridge rate(1h)\nauto-triggered", fc="#ffedd5", ec="#ea580c")
box(81, 59, 15, 13, "CloudWatch", "logs + metrics\n(measured service)", fc="#ffedd5", ec="#ea580c")

# Azure group
group(28, 6, 70, 36, "Microsoft Azure  (Public cloud, FaaS/PaaS)", "#eff6ff", "#0369a1")
box(31, 23, 19, 11, "Functions HTTP host", "HTTPS-only, TLS 1.2\nfunction keys", fc="#dbeafe", ec="#0369a1")
box(31, 9, 19, 10, "Entra ID (Easy Auth)", "OAuth2 / OIDC\nbearer validation", fc="#dbeafe", ec="#0369a1")
box(56, 23, 20, 11, "Function App", "Python v2 model\nFlex Consumption 512 MB, <=40 inst.", fc="#dbeafe", ec="#0369a1")
box(56, 9, 20, 10, "Timer trigger", "CRON 0 0 * * * *\nauto-triggered", fc="#dbeafe", ec="#0369a1")
box(81, 16, 15, 13, "App Insights", "logs + metrics\n(measured service)", fc="#dbeafe", ec="#0369a1")

# shared core
box(104, 38, 22, 14, "climate_core.py", "shared, stdlib-only\nrouter + processing\n(same code on both clouds)",
    fc="#f0fdf4", ec="#15803d")

# data sources
group(128, 20, 20, 52, "Data sources", "#f8fafc", "#475569")
box(130, 52, 16, 13, "OpenWeatherMap", "REST/JSON over HTTPS\nAPI key in env var\n(live weather + AQI)", fc="#ffffff", ec="#475569", fs=9)
box(130, 26, 16, 15, "Global Climate\nChange dataset", "Kaggle/OWID CO2 +\nNASA GISTEMP temp\nCSV bundled in pkg", fc="#ffffff", ec="#475569", fs=9)

# arrows: consumers
arrow(20, 49, 31, 71, "HTTPS GET/POST", "#ea580c")
arrow(20, 43, 31, 28, "HTTPS GET/POST", "#0369a1")
arrow(20, 30, 31, 56, "token", "#4f46e5", "--")
arrow(20, 25, 31, 13, "token", "#4f46e5", "--")
arrow(40.5, 62.5, 40.5, 65.6, "", "#ea580c")
arrow(40.5, 19.5, 40.5, 22.6, "", "#0369a1")
arrow(50.4, 71.5, 55.6, 71.5, "", "#ea580c")
arrow(50.4, 28.5, 55.6, 28.5, "", "#0369a1")
arrow(76.4, 70, 80.6, 67, "", "#ea580c")
arrow(76.4, 57, 80.6, 62, "", "#ea580c")
arrow(76.4, 27, 80.6, 24, "", "#0369a1")
arrow(76.4, 14, 80.6, 19, "", "#0369a1")
# to core
arrow(98.8, 52, 104, 47, "functions\nimport", "#15803d", lx=0.5, ly=2.5)
arrow(98.8, 39, 104, 43, "functions\nimport", "#15803d", lx=0.5, ly=-4)
# core to sources
arrow(126.4, 48, 129.6, 57, "HTTPS", "#475569", lx=-1.5)
arrow(126.4, 40, 129.6, 34, "file read\n(cached)", "#475569", lx=0, ly=-6)

# NIST legend
ax.text(2, 17, "NIST essential characteristics", fontsize=9.5, weight="bold")
for i, t in enumerate(["On-demand self-service: IaC (SAM / az CLI)",
                       "Broad network access: HTTPS REST/JSON",
                       "Resource pooling: multi-tenant FaaS hosts",
                       "Rapid elasticity: per-request scale-out",
                       "Measured service: per-ms / GB-s billing"]):
    ax.text(2, 14 - i * 2.6, "- " + t, fontsize=7.6)

fig.tight_layout()
fig.savefig(OUT / "architecture.png", dpi=140)
fig.savefig(OUT / "architecture.svg")
print("ok")
