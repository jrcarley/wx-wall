# Weather wall

Wall display: radar loop, ASOS + mesonet obs, traffic, and MARC trains with a delay banner.

## Files
- `index.html` — the whole display. Settings are in `CONFIG` at the top of the script.
- `marc.json` — Kensington departures. The GitHub Action rebuilds it weekly.
- `vendor/` — local copies of Leaflet 1.9.4 and protobufjs 7.6.6 (no CDN scripts).
- `tools/serve.py` — local demo server: serves only the page's files and relays the MARC feeds.
- `tools/build_marc.py` — builds `marc.json` from MDOT MTA's MARC GTFS (standard library only).
- `tools/marc-proxy.js` — Cloudflare Worker that adds CORS headers to the MARC realtime feeds.
- `.github/workflows/marc.yml` — weekly schedule refresh. Run it once by hand after the first push.

## Demo on a Mac
    cd wx-wall
    python3 tools/build_marc.py --station Kensington   # once, makes marc.json
    python3 tools/serve.py                               # serves the page + relays MARC feeds
Open http://localhost:8000/?marc=http://localhost:8000/proxy&tt=TOMTOM_KEY&carto=CARTO_KEY
(keys only needed the first time; both optional). TomTom = traffic layer. CARTO = dark basemap (free key, no account:
carto.com/basemaps/apikey); without it the page falls back to a dimmed OpenStreetMap. Full screen: Ctrl+Cmd+F in Chrome.
Tablet-sized preview: DevTools > device toolbar, e.g. 1280x800.

## Radar
- Primary (NWS GeoServer, opengeo.ncep.noaa.gov): MRMS 1 km quality-controlled reflectivity at every zoom, and
  LWX super-res velocity near home (Velocity button). Set `LOCAL_REFLECTIVITY: 'site'` for LWX super-res reflectivity near home.
- Backup (Iowa Environmental Mesonet): only fetched while NWS fails; the status line says "using IEM backup".

## NWS alerts
- Banner for any active watch/warning/advisory/statement covering `HOME` (NWS hazard colors); tap for full text.
- Storm-based warning polygons for `NWS_OBS_STATES` drawn on the map; tap one for details. Refreshed every 2 minutes.
- Hazardous Weather Outlook from the local office (taken from the forecast lookup, LWX here) under the forecast; tap to read.

## Observations
- Airport stations (ASOS/AWOS): NWS API (`api.weather.gov`). Every airport station in `NWS_OBS_STATES` is listed once a day;
  observations are fetched only for the stations drawn at the current zoom. Iowa Environmental Mesonet is the backup. Mesonet layer (Maryland RWIS road-weather + RAWS/DCP sites): IEM only.
  No keys needed.

## Kiosk URL
    https://<you>.github.io/<repo>/?tt=TOMTOM_KEY&carto=CARTO_KEY&marc=https://<worker>.workers.dev

Options: `&view=regional`, `&mode=dad`. Keys are saved in the tablet's browser storage after the first load.

## MARC
- Live train positions come from the vehicle-positions feed (`feed=vp`). If you deployed the Cloudflare Worker before
  this was added, paste the updated `tools/marc-proxy.js` into it and deploy again.
- The page's Content-Security-Policy only allows a MARC proxy on `*.workers.dev` or localhost. If you put the Worker on a custom domain, add it to `connect-src` in the `<meta http-equiv="Content-Security-Policy">` tag.
- Watched lines: `MARC_WATCH_LINES` (default Brunswick). The banner shows active MTA alerts for those lines, plus trains
  leaving within `MARC_LOOKAHEAD_MIN` that are at least `MARC_DELAY_MIN` late or canceled.
  Tap the banner to snooze it; a new problem brings it back.
- More stations: add `--station "Union Station"` (or any other) in `marc.yml`.
