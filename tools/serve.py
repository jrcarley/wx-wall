#!/usr/bin/env python3
"""Local demo server for the weather wall (standard library only).

Serves ONLY the page's own files (an allowlist) and relays the two MARC
realtime feeds, standing in for the Cloudflare Worker while you demo on a laptop.
Binds to 127.0.0.1 and rejects requests whose Host isn't localhost (blocks DNS rebinding).

  python3 tools/serve.py            # then open the URL it prints
  python3 tools/serve.py --port 9000
"""
import argparse, http.server, os, urllib.parse, urllib.request

FEEDS = {
    "tu": "https://mdotmta-gtfs-rt.s3.amazonaws.com/MARC+RT/marc-tu.pb",
    "vp": "https://mdotmta-gtfs-rt.s3.amazonaws.com/MARC+RT/marc-vp.pb",
    "alerts": "https://feeds.mta.maryland.gov/alerts.pb",
}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = {  # URL path -> (file relative to ROOT, content type)
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/marc.json": ("marc.json", "application/json"),
    "/vendor/leaflet-1.9.4.js": ("vendor/leaflet-1.9.4.js", "text/javascript"),
    "/vendor/leaflet-1.9.4.css": ("vendor/leaflet-1.9.4.css", "text/css"),
    "/vendor/protobuf-7.6.6.min.js": ("vendor/protobuf-7.6.6.min.js", "text/javascript"),
}
PORT = 8000


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "weather-wall"
    sys_version = ""

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        host = (self.headers.get("Host") or "").lower()
        if host not in {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}:
            return self.send_error(403, "bad host")
        path = urllib.parse.urlparse(self.path).path
        if path.rstrip("/") == "/proxy":
            feed = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("feed", [""])[0]
            return self.relay(feed, head)
        entry = FILES.get(path)
        if not entry:
            return self.send_error(404)
        try:
            with open(os.path.join(ROOT, entry[0]), "rb") as f:
                body = f.read()
        except OSError:
            return self.send_error(404)
        self.reply(200, entry[1], body, head)

    def relay(self, feed, head):
        src = FEEDS.get(feed)
        if not src:
            return self.send_error(404, "unknown feed")
        try:
            req = urllib.request.Request(src, headers={"User-Agent": "weather-wall/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                body = r.read(20_000_000)
        except Exception as e:  # upstream down or unreachable
            return self.send_error(502, "upstream error")
        self.reply(200, "application/x-protobuf", body, head, cors=True)

    def reply(self, code, ctype, body, head, cors=False):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cors:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if not head:
            self.wfile.write(body)


def main():
    global PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    PORT = ap.parse_args().port
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Weather wall: http://localhost:{PORT}/?marc=http://localhost:{PORT}/proxy")
    print("Add &tt=YOUR_TOMTOM_KEY&carto=YOUR_CARTO_KEY once; the browser remembers them. Ctrl+C to stop.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
