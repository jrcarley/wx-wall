#!/usr/bin/env python3
"""Build marc.json for the weather wall from MDOT MTA's MARC GTFS.

Keeps only departures from the stations you care about, plus the service
calendar, route names and agency ids, so the page stays small and needs no
zip parsing. Exits non-zero (so the weekly Action won't commit) if the result
looks broken.

  python tools/build_marc.py --station Kensington --out marc.json
  python tools/build_marc.py --gtfs marc.zip --station Kensington --station "Union Station"

Standard library only.
"""
import argparse, csv, io, json, re, sys, urllib.request, zipfile
from datetime import date, datetime, timedelta, timezone

GTFS_URL = "https://feeds.mta.maryland.gov/gtfs/marc"
MAX_ZIP = 200_000_000
TIME = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?$")
TOWARD_DC = re.compile(r"union|washington", re.I)   # every MARC line ends at Union Station


def read(z, name):
    try:
        with z.open(name) as f:
            rows = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", errors="replace"))
            return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in rows]
    except KeyError:
        return []


def direction(trip):
    d = trip.get("direction_id", "")
    if d in ("0", "1"):
        return int(d)
    return 0 if TOWARD_DC.search(trip.get("trip_headsign", "")) else 1


def active_soon(services, days=7):
    today = date.today()
    for s in services.values():
        for i in range(days):
            d = today + timedelta(days=i)
            k = d.strftime("%Y%m%d")
            if k in s.get("remove", []):
                continue
            if k in s.get("add", []):
                return True
            if s.get("days") and s["days"][d.weekday()] == 1 and s["start"] <= k <= s["end"]:
                return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gtfs", help="local GTFS zip (default: download from MDOT MTA)")
    ap.add_argument("--station", action="append", required=True,
                    help="stop_name substring, case-insensitive; repeatable")
    ap.add_argument("--label", help="title shown on the card (default: first station)")
    ap.add_argument("--out", default="marc.json")
    ap.add_argument("--min-deps", type=int, default=10, help="fail if fewer departures than this")
    a = ap.parse_args()

    if a.gtfs:
        data = open(a.gtfs, "rb").read()
    else:
        req = urllib.request.Request(GTFS_URL, headers={"User-Agent": "weather-wall/1.0"})
        data = urllib.request.urlopen(req, timeout=60).read(MAX_ZIP + 1)
    if len(data) > MAX_ZIP:
        sys.exit("GTFS download is unexpectedly large; refusing.")
    z = zipfile.ZipFile(io.BytesIO(data))

    pats = [s.lower() for s in a.station]
    stops = {s["stop_id"]: s.get("stop_name", "") for s in read(z, "stops.txt")
             if s.get("stop_id") and any(p in s.get("stop_name", "").lower() for p in pats)}
    if not stops:
        sys.exit(f"No stops matched {a.station}. Check stop names in stops.txt.")

    routes = {r["route_id"]: {"short": r.get("route_short_name", ""), "long": r.get("route_long_name", ""),
                              "color": r.get("route_color", "")} for r in read(z, "routes.txt") if r.get("route_id")}
    agencies = sorted({r["agency_id"] for r in read(z, "agency.txt") if r.get("agency_id")})
    trips = {t["trip_id"]: t for t in read(z, "trips.txt") if t.get("trip_id")}

    stop_times = read(z, "stop_times.txt")
    last_seq = {}
    for st in stop_times:
        try:
            seq = int(st.get("stop_sequence", ""))
        except ValueError:
            continue
        last_seq[st.get("trip_id")] = max(seq, last_seq.get(st.get("trip_id"), -1))

    deps = []
    for st in stop_times:
        if st.get("stop_id") not in stops:
            continue
        t = trips.get(st.get("trip_id"))
        if not t or not t.get("service_id"):
            continue
        if st.get("pickup_type") == "1":            # drop-off only: not a departure here
            continue
        if st.get("stop_sequence", "").isdigit() and int(st["stop_sequence"]) == last_seq.get(t["trip_id"]):
            continue                                  # trip ends here: an arrival, not a departure
        dep = st.get("departure_time") or st.get("arrival_time", "")
        if not TIME.match(dep):                       # blank (non-timepoint) or junk
            continue
        deps.append({
            "trip": t["trip_id"], "route": t.get("route_id", ""), "svc": t["service_id"],
            "stop": st["stop_id"], "dep": dep,
            "headsign": t.get("trip_headsign") or routes.get(t.get("route_id"), {}).get("long", ""),
            "num": t.get("trip_short_name", ""),
            "dir": direction(t),
        })
    deps.sort(key=lambda d: (len(d["dep"]), d["dep"]))

    used = {d["svc"] for d in deps}
    services = {}
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    for c in read(z, "calendar.txt"):
        if c.get("service_id") in used:
            try:
                services[c["service_id"]] = {"days": [int(c.get(d) or 0) for d in days],
                                             "start": c["start_date"], "end": c["end_date"]}
            except (KeyError, ValueError):
                continue
    for c in read(z, "calendar_dates.txt"):
        if c.get("service_id") not in used or not c.get("date"):
            continue
        s = services.setdefault(c["service_id"], {})
        s.setdefault("add" if c.get("exception_type") == "1" else "remove", []).append(c["date"])

    if len(deps) < a.min_deps:
        sys.exit(f"Only {len(deps)} departures found (< {a.min_deps}); not writing {a.out}.")
    if not active_soon(services):
        sys.exit(f"No service runs in the next 7 days; feed may be expired. Not writing {a.out}.")

    names = sorted(set(stops.values()))
    out = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "station_label": a.label or re.sub(r"\s+(marc\s+)?station$", "", names[0], flags=re.I).title(),
        "stops": stops,
        "agencies": agencies,
        "routes": {rid: routes.get(rid, {"short": "", "long": rid, "color": ""})
                   for rid in sorted(set(routes) | {d["route"] for d in deps})},
        "services": services,
        "deps": deps,
    }
    with open(a.out, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"{a.out}: {len(deps)} departures at {names}, {len(services)} service patterns")


if __name__ == "__main__":
    main()
