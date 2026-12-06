"""Build data/global_climate_change.csv from public sources.

The Kaggle "Global Climate Change" datasets are re-publications of Our World in
Data (CO2) and NASA GISTEMP / Berkeley Earth (temperature).  Kaggle needs an
authenticated download, so this script rebuilds an equivalent, small, open
dataset straight from the upstream sources:

  * CO2:          https://github.com/owid/co2-data   (CC-BY 4.0)
  * Temperature:  https://data.giss.nasa.gov/gistemp (NASA GISTEMP v4, public domain)

Usage:  python scripts/build_dataset.py [owid-co2.csv] [GLB.Ts+dSST.csv]
(downloads the files when no paths are given)
"""
import csv, io, sys, urllib.request
from pathlib import Path

OWID = "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv"
GISS = "https://data.giss.nasa.gov/gistemp/tabledata_v4/GLB.Ts+dSST.csv"
COUNTRIES = ["World", "India", "China", "United States", "United Kingdom", "Germany",
             "France", "Japan", "Brazil", "Russia", "Australia", "Canada",
             "South Africa", "Indonesia", "Nigeria"]
FIRST_YEAR = 1950
OUT = Path(__file__).resolve().parent.parent / "data" / "global_climate_change.csv"


def _read(src, url):
    if src:
        return Path(src).read_text(encoding="utf-8")
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode("utf-8")


def main():
    owid = _read(sys.argv[1] if len(sys.argv) > 1 else None, OWID)
    giss = _read(sys.argv[2] if len(sys.argv) > 2 else None, GISS)

    anomaly = {}
    for row in csv.reader(io.StringIO("\n".join(giss.splitlines()[1:]))):
        if row and row[0].isdigit() and row[13] not in ("***", ""):
            anomaly[int(row[0])] = float(row[13])

    out = []
    for row in csv.DictReader(io.StringIO(owid)):
        y = int(row["year"])
        if row["country"] in COUNTRIES and y >= FIRST_YEAR and y in anomaly and row["co2"]:
            out.append({
                "year": y,
                "country": row["country"],
                "iso_code": row["iso_code"] or "OWID_WRL",
                "co2_mt": round(float(row["co2"]), 3),
                "co2_per_capita_t": round(float(row["co2_per_capita"] or 0), 3),
                "population": int(float(row["population"])) if row["population"] else "",
                "global_temp_anomaly_c": anomaly[y],
            })
    out.sort(key=lambda r: (r["country"], r["year"]))
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"wrote {len(out)} rows to {OUT}")


if __name__ == "__main__":
    main()
