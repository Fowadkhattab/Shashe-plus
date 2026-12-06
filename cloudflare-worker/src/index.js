/**
 * Shashe Plus - TMDB read-only API proxy
 * Configure secret: TMDB_READ_ACCESS_TOKEN
 * Deploy as a Cloudflare Worker, then set the app's TMDB_PROXY_URL.
 */
const TMDB = "https://api.themoviedb.org/3";
const ALLOWED = [
  /^\/trending\/(movie|tv)\/(day|week)$/,
  /^\/search\/(multi|movie|tv)$/,
  /^\/discover\/(movie|tv)$/,
  /^\/(movie|tv)\/\d+$/,
  /^\/(movie|tv)\/\d+\/watch\/providers$/,
  /^\/(movie|tv)\/\d+\/credits$/
];

function cors(origin) {
  return {
    "Access-Control-Allow-Origin": origin || "*",
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
    "Vary": "Origin"
  };
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "*";
    const headers = cors(origin);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers });
    }
    if (request.method !== "GET") {
      return Response.json({ error: "Method not allowed" }, { status: 405, headers });
    }
    if (url.pathname === "/health") {
      return Response.json({ ok: true, service: "shashe-plus-tmdb-proxy" }, { headers });
    }
    if (!env.TMDB_READ_ACCESS_TOKEN) {
      return Response.json({ error: "TMDB proxy is not configured" }, { status: 503, headers });
    }
    if (!ALLOWED.some((pattern) => pattern.test(url.pathname))) {
      return Response.json({ error: "Endpoint not allowed" }, { status: 404, headers });
    }

    const upstream = new URL(TMDB + url.pathname);
    for (const [key, value] of url.searchParams) {
      if (["language", "region", "page", "query", "include_adult", "sort_by",
           "with_genres", "primary_release_date.gte", "first_air_date.gte",
           "primary_release_date.lte", "first_air_date.lte", "append_to_response"].includes(key)) {
        upstream.searchParams.set(key, value);
      }
    }
    if (!upstream.searchParams.has("language")) upstream.searchParams.set("language", "ar");
    if (!upstream.searchParams.has("region")) upstream.searchParams.set("region", "SY");
    if (!upstream.searchParams.has("page")) upstream.searchParams.set("page", "1");

    const cacheKey = new Request(upstream.toString(), { method: "GET" });
    const cache = caches.default;
    const cached = await cache.match(cacheKey);
    if (cached) {
      const response = new Response(cached.body, cached);
      Object.entries(headers).forEach(([k, v]) => response.headers.set(k, v));
      response.headers.set("X-Cache", "HIT");
      return response;
    }

    const response = await fetch(upstream.toString(), {
      headers: {
        "Authorization": "Bearer " + env.TMDB_READ_ACCESS_TOKEN,
        "Accept": "application/json"
      }
    });
    const body = await response.text();
    const outHeaders = new Headers(headers);
    outHeaders.set("Content-Type", "application/json; charset=utf-8");
    outHeaders.set("Cache-Control", response.ok ? "public, max-age=300" : "no-store");
    if (!response.ok) {
      return new Response(body, { status: response.status, headers: outHeaders });
    }
    const result = new Response(body, { status: 200, headers: outHeaders });
    const cacheCopy = result.clone();
    ctx.waitUntil(cache.put(cacheKey, cacheCopy));
    result.headers.set("X-Cache", "MISS");
    return result;
  }
};
