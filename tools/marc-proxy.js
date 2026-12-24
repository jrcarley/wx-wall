// Cloudflare Worker: CORS pass-through for the three MARC GTFS-realtime feeds.
// Deploy: Cloudflare dashboard > Workers > Create > paste this > Deploy.
// Then open the wall page with ?marc=https://<your-worker>.workers.dev
const FEEDS = {
  tu: "https://mdotmta-gtfs-rt.s3.amazonaws.com/MARC+RT/marc-tu.pb",
  vp: "https://mdotmta-gtfs-rt.s3.amazonaws.com/MARC+RT/marc-vp.pb",
  alerts: "https://feeds.mta.maryland.gov/alerts.pb",
};

export default {
  async fetch(request) {
    const src = FEEDS[new URL(request.url).searchParams.get("feed")];
    if (!src) return new Response("unknown feed", { status: 404 });
    const upstream = await fetch(src, { cf: { cacheTtl: 20, cacheEverything: true } });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "content-type": "application/x-protobuf",
        "access-control-allow-origin": "*",
        "cache-control": "max-age=20",
      },
    });
  },
};
