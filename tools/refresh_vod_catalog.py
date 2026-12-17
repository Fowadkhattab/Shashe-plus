#!/usr/bin/env python3
"""Refresh a small, verified Internet Archive VOD catalogue for Shashe Plus."""
import json, re, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

API = "https://archive.org/advancedsearch.php"
FIELDS = ["identifier","title","year","creator","language","licenseurl","publicdate","subject","collection","series_title","series","show","program_title","season","season_number","episode","episode_number","episode_title"]
QUERIES = {
    "movies": 'mediatype:movies AND year:[2015 TO 9999] AND (collection:feature_films OR collection:scifi_horror OR collection:public_domain_movies) AND licenseurl:http*',
    "series": 'mediatype:movies AND year:[2015 TO 9999] AND (collection:television OR collection:tvseries OR collection:community_tv) AND licenseurl:http*',
}
OUT = Path("catalog/vod-catalog.json")
BLOCK = re.compile(r"iran|iranian|persian|farsi|kurdish|kurdistan|إيران|ايران|ایرانی|فارسی|فارسي|كردي|کردی", re.I)

def request_json(url, timeout=25):
    req = Request(url, headers={"User-Agent":"ShashePlus-VOD-Catalog/1.0 (metadata catalogue)","Accept":"application/json"})
    with urlopen(req, timeout=timeout) as response:
        if response.status != 200: raise RuntimeError(f"HTTP {response.status}")
        return json.loads(response.read(15 * 1024 * 1024).decode("utf-8"))

def search(query):
    params = [("q", query), ("rows", "100"), ("page", "1"), ("output", "json"), ("sort[]", "-publicdate")]
    params += [("fl[]", field) for field in FIELDS]
    data = request_json(API + "?" + urlencode(params))
    return data.get("response", {}).get("docs", [])

def text(value):
    if isinstance(value, list): return " ".join(str(x) for x in value if x is not None)
    return "" if value is None else str(value)

def allowed_license(value):
    u = text(value).lower().strip()
    return (
        "creativecommons.org/publicdomain/" in u or
        "creativecommons.org/licenses/publicdomain/" in u or
        re.search(r"creativecommons\.org/licenses/(?:by|by-sa)/(?:1\.0|2\.[05]|3\.0|4\.0)/?(?:$|[?#])", u) is not None
    )

def modern_year(value):
    m = re.search(r"(?:19|20)\d{2}", text(value))
    return bool(m and int(m.group(0)) >= 2015)

def choose_video(files):
    choices = []
    for f in files or []:
        name = text(f.get("name"))
        fmt = text(f.get("format")).lower()
        size = int(f.get("size") or 0) if str(f.get("size") or "0").isdigit() else 0
        if name.lower().endswith(".mp4") and not re.search(r"thumb|thumbnail|sample|preview|trailer|poster", name, re.I) and size > 1_000_000 and (not fmt or re.search(r"mpeg-?4|mp4|video", fmt)):
            choices.append((size, name))
    choices.sort(reverse=True)
    return choices[0][1] if choices else ""

def verify(doc, kind):
    ident = text(doc.get("identifier"))
    if not ident: return None
    try:
        record = request_json("https://archive.org/metadata/" + quote(ident, safe=""))
        md = record.get("metadata") or {}
        if not allowed_license(md.get("licenseurl")): return None
        if not modern_year(md.get("year") or doc.get("year")): return None
        if md.get("access-restricted-item") or BLOCK.search(" ".join(text(md.get(k)) for k in ("language","country","coverage","region","place","location","subject"))): return None
        tags = " ".join(text(md.get(k)) for k in ("subject","collection","type")).lower()
        is_series = bool(re.search(r"television|classic_tv|classic tv|tv series|tv show|web series|serial|episodes|tvarchive|tvseries|community_tv", tags))
        if (kind == "series") != is_series: return None
        filename = choose_video(record.get("files"))
        if not filename: return None
        title = text(md.get("title") or doc.get("title") or ident)
        series_name = text(md.get("series_title") or md.get("series") or md.get("show") or md.get("program_title"))
        season = int(text(md.get("season_number") or md.get("season") or "0")) if text(md.get("season_number") or md.get("season") or "0").isdigit() else 0
        episode = int(text(md.get("episode_number") or md.get("episode") or "0")) if text(md.get("episode_number") or md.get("episode") or "0").isdigit() else 0
        encoded_file = "/".join(quote(part, safe="") for part in filename.split("/"))
        video = "https://archive.org/download/" + quote(ident, safe="") + "/" + encoded_file
        return {
            "id": ident, "name": title, "title": title, "kind": kind[:-1] if kind.endswith("s") else kind,
            "url": video, "video": video, "poster": "https://archive.org/services/img/" + quote(ident, safe=""),
            "logo": "https://archive.org/services/img/" + quote(ident, safe=""),
            "description": text(md.get("description") or md.get("abstract") or md.get("notes"))[:1800],
            "year": text(md.get("year") or doc.get("year")), "creator": text(md.get("creator") or doc.get("creator")),
            "license": text(md.get("licenseurl")), "licenseUrl": text(md.get("licenseurl")),
            "source": "archive", "sourceName": "Internet Archive",
            "sourceUrl": "https://archive.org/details/" + quote(ident, safe=""),
            "archiveSource": "https://archive.org/details/" + quote(ident, safe=""),
            "group": "مسلسلات" if kind == "series" else "أفلام",
            "seriesName": series_name or (title if kind == "series" else ""),
            "season": season or 1, "episodeNumber": episode or 1,
            "episodeTitle": text(md.get("episode_title") or title),
        }
    except Exception:
        return None

def main():
    old = {"movies": [], "series": []}
    if OUT.exists():
        try: old = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception: pass
    results = {"movies": [], "series": []}
    stats = {}
    for kind, query in QUERIES.items():
        docs = search(query)
        found = []
        with ThreadPoolExecutor(max_workers=10) as pool:
            futures = [pool.submit(verify, doc, kind) for doc in docs]
            for future in as_completed(futures):
                item = future.result()
                if item: found.append(item)
        found.sort(key=lambda x: (x.get("year",""), x.get("name","")), reverse=True)
        limit = 80 if kind == "movies" else 160
        merged = {}
        for item in found[:limit] + (old.get(kind, []) if not found else []):
            merged.setdefault(item.get("id") or item.get("url"), item)
        results[kind] = list(merged.values())[:limit]
        stats[kind] = {"searched": len(docs), "verified": len(found), "published": len(results[kind])}
    if not results["movies"] and not results["series"] and (old.get("movies") or old.get("series")):
        results = {"movies": old["movies"], "series": old["series"]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schemaVersion": 1, "generatedAt": int(time.time()), "provider": "Internet Archive", "stats": stats, "movieCount": len(results["movies"]), "seriesEpisodeCount": len(results["series"]), "movies": results["movies"], "series": results["series"]}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print("VOD catalogue:", json.dumps(stats, ensure_ascii=False))
    print("Published", payload["movieCount"], "movies and", payload["seriesEpisodeCount"], "series episodes")

if __name__ == "__main__":
    main()
