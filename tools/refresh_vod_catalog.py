#!/usr/bin/env python3
"""Build Shashe Plus VOD feed from curated public playlists and verified open archives."""
import json, re, time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen

UPSTREAM = "https://dearbulut.github.io/iptv/api/v1/vod.json"
API = "https://archive.org/advancedsearch.php"
FIELDS = ["identifier","title","year","date","creator","language","licenseurl","publicdate","subject","collection","series_title","series","show","program_title","season","season_number","episode","episode_number","episode_title"]
QUERIES = {
    "movies": 'mediatype:movies AND (collection:feature_films OR collection:scifi_horror OR collection:public_domain_movies OR collection:prelinger OR collection:fedflix) AND licenseurl:http*',
    "series": 'mediatype:movies AND (collection:television OR collection:tvseries OR collection:community_tv OR collection:classic_tv OR collection:tvarchive) AND licenseurl:http*',
}
OUT = Path("catalog/vod-catalog.json")
BLOCK = re.compile(r"iran|iranian|persian|farsi|kurdish|kurdistan|إيران|ايران|ایرانی|فارسی|فارسي|كردي|کردی", re.I)
PROMO = re.compile(r"promo|teaser|trailer|countdown|continuity|commercial|advert|intro|opening theme|theme song|clip|preview|bumper|tv spot|vhs rip|compilation|behind the scenes", re.I)
NON_FEATURE = re.compile(
    r"tutorial|how[- ]to|software|release notes|new features|workflow|live session|"
    r"developers? ask|ask me anything|sculpting|rendering in|polishing|official overview|"
    r"supernanny|full episode|children.?s tv collection|volume\s*\d+|"
    r"vhs|dvd|blu[ -]?ray|remaster|colori[sz]ed|compilation|behind the scenes|"
    r"discussion of (?:the )?(?:documentary|film)|documentary.{0,50}(?:discussion|conversation)|"
    r"\b(?:lecture|webcast|conference|panel discussion)\b|national film registry announcement|"
    r"fashion at the library|documentary project|documentary history|"
    r"rehearsal and performance|paper print fragments",
    re.I,
)
FEATURE_CATEGORIES = re.compile(
    r"feature films?|open movies?|animation|film noir|movies?|comedy|"
    r"sci.?fi|horror|documentar(?:y|ies)|short films?|independent films?",
    re.I,
)

def confirmed_release_year(item, title=None):
    """Use a year in the work title or an explicitly named release-year field only."""
    title = text(title if title is not None else item.get("title") or item.get("name"))
    match = re.search(r"(?<!\d)((?:19|20)\d{2})(?!\d)", title)
    if match:
        return int(match.group(1))
    explicit = text(item.get("release_year") or item.get("original_release_year") or
                    item.get("releaseYear") or item.get("originalReleaseYear"))
    match = re.search(r"(?<!\d)((?:19|20)\d{2})(?!\d)", explicit)
    return int(match.group(1)) if match else 0

def valid_movie_candidate(item, title, metadata_text, categories):
    # Release year is optional metadata, never an eligibility gate for films.
    combined = " ".join((title, metadata_text, text(categories)))
    if NON_FEATURE.search(combined) or PROMO.search(title) or BLOCK.search(combined):
        return False
    return bool(FEATURE_CATEGORIES.search(text(categories)))

def request_json(url, timeout=35, max_bytes=45*1024*1024):
    req = Request(url, headers={"User-Agent":"ShashePlus-VOD-Catalog/1.0","Accept":"application/json"})
    with urlopen(req, timeout=timeout) as response:
        if response.status != 200: raise RuntimeError(f"HTTP {response.status}")
        raw = response.read(max_bytes + 1)
        if len(raw) > max_bytes: raise RuntimeError("response too large")
        return json.loads(raw.decode("utf-8"))

def deduplicate_movie_titles(items):
    """Remove duplicate uploads of the same named film and confirmed release year."""
    result = []
    seen = set()
    for item in items:
        title = text(item.get("title") or item.get("name"))
        year = text(item.get("releaseYear") or item.get("year") or "")
        if title and year and year.isdigit() and int(year) > 0:
            normalized = re.sub(r"\\b(?:19|20)\\d{2}\\b", " ", title.lower())
            normalized = re.sub(r"\\b(?:dubbed|subtitled|english|full movie)\\b", " ", normalized)
            normalized = re.sub(r"[^a-z0-9\\u0600-\\u06ff]+", " ", normalized).strip()
            key = (normalized, str(int(year)))
            if normalized and key in seen:
                continue
            if normalized:
                seen.add(key)
        result.append(item)
    return result


def write_catalog(payload):
    # Keep the first date each item entered the Shashe Plus catalogue.
    # New IDs receive the current import time; existing IDs retain their date
    # across scheduled refreshes so the app can sort by actual catalogue arrival.
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    previous = {}
    if OUT.exists():
        try:
            old_payload = json.loads(OUT.read_text(encoding="utf-8"))
            for key in ("movies", "series"):
                for item in old_payload.get(key, []) or []:
                    identity = str(item.get("id") or item.get("url") or "")
                    if identity:
                        previous[identity] = item.get("addedAt") or now
        except (OSError, ValueError, TypeError):
            previous = {}
    for key in ("movies", "series"):
        for item in payload.get(key, []) or []:
            identity = str(item.get("id") or item.get("url") or "")
            item["addedAt"] = previous.get(identity, now)
        payload[key].sort(key=lambda item: str(item.get("addedAt") or ""), reverse=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

def from_nexus():
    data = request_json(UPSTREAM, timeout=50)
    raw_movies = data.get("movies") or []
    raw_series = data.get("series") or []
    if not isinstance(raw_movies, list) or not isinstance(raw_series, list) or not raw_movies:
        raise ValueError("upstream VOD feed has no catalogue")
    movies = []
    for item in raw_movies:
        url = str(item.get("url") or "")
        if not url.startswith(("https://", "http://")): continue
        lic = item.get("license") or {}
        title = str(item.get("title") or item.get("id") or "").strip()
        year = str(item.get("year") or "")
        license_url = str(lic.get("url") or "")
        source_url = str(item.get("source_url") or "")
        metadata_text = " ".join(str(item.get(k) or "") for k in ("description", "creator", "categories"))
        categories = item.get("categories") or []
        release_year = confirmed_release_year(item, title)
        if not title or not allowed_license(license_url): continue
        if not valid_movie_candidate(item, title, metadata_text, categories): continue
        if not source_url.startswith("https://archive.org/details/"): continue
        if "archive.org/download/" not in url: continue
        movies.append({
            "id": str(item.get("id") or url), "name": title, "title": title, "kind": "movie",
            "url": url, "video": url, "poster": item.get("poster") or "", "logo": item.get("poster") or "",
            "description": item.get("description") or "", "year": str(release_year), "releaseYear": release_year,
            "creator": item.get("creator") or "", "license": lic.get("label") or "",
            "licenseUrl": lic.get("url") or "", "source": "archive", "sourceName": "IPTV Nexus VOD",
            "sourceUrl": item.get("source_url") or "", "archiveSource": item.get("source_url") or "",
            "group": " • ".join(item.get("categories") or ["أفلام"]),
            "genres": item.get("genres") or item.get("genre") or item.get("categories") or [],
            "productionCountries": item.get("productionCountries") or item.get("production_countries") or item.get("countries") or [],
            "originCountry": item.get("originCountry") or item.get("origin_country") or "",
            "country": item.get("country") or "",
            "addedAt": item.get("addedAt") or item.get("publicdate") or item.get("date_added") or item.get("date") or "",
            "runtime": item.get("runtime") or 0
        })
    episodes = []
    for show in raw_series:
        show_name = str(show.get("title") or show.get("id") or "").strip()
        if not show_name: continue
        lic = show.get("license") or {}
        poster = show.get("poster") or ""
        year = str(show.get("year") or "")
        source_url = str(show.get("source_url") or "")
        license_url = str(lic.get("url") or "")
        metadata_text = " ".join(str(show.get(k) or "") for k in ("description", "creator", "categories"))
        if not allowed_license(license_url) or not valid_series_year(year): continue
        if PROMO.search(show_name) or BLOCK.search(metadata_text): continue
        if not source_url.startswith("https://archive.org/details/"): continue
        for idx, ep in enumerate(show.get("episodes") or [], 1):
            url = str(ep.get("url") or "")
            if not url.startswith(("https://", "http://")): continue
            ep_title = str(ep.get("title") or f"الحلقة {ep.get('episode') or idx}")
            episodes.append({
                "id": str(ep.get("id") or f"{show.get('id')}-e{idx}"),
                "name": ep_title, "title": ep_title, "kind": "series",
                "url": url, "video": url, "poster": poster, "logo": poster,
                "description": show.get("description") or "", "year": year,
                "creator": show.get("creator") or "", "license": lic.get("label") or "",
                "licenseUrl": lic.get("url") or "", "source": "archive",
                "sourceName": "IPTV Nexus VOD", "sourceUrl": source_url,
                "archiveSource": source_url, "group": "مسلسلات",
                "genres": ep.get("genres") or show.get("genres") or show.get("genre") or show.get("categories") or [],
                "productionCountries": ep.get("productionCountries") or show.get("productionCountries") or show.get("production_countries") or show.get("countries") or [],
                "originCountry": ep.get("originCountry") or show.get("originCountry") or show.get("origin_country") or "",
                "country": ep.get("country") or show.get("country") or "",
                "addedAt": ep.get("addedAt") or ep.get("publicdate") or show.get("addedAt") or show.get("publicdate") or show.get("date_added") or show.get("date") or "",
                "seriesName": show_name, "season": int(ep.get("season") or 1),
                "episodeNumber": int(ep.get("episode") or idx), "episodeTitle": ep_title,
                "runtime": ep.get("runtime") or 0
            })
    syrian = re.compile(r"syria|syrian|سوري|سوريا|دمشق|حلب", re.I)
    movies.sort(key=lambda x: (str(x.get("addedAt") or ""), bool(syrian.search(" ".join((x["name"], x["description"], x["creator"], x["group"])))), int(x["year"]) if x["year"].isdigit() else 0, x["name"].lower()), reverse=True)
    episodes.sort(key=lambda x: (str(x.get("addedAt") or ""), bool(syrian.search(" ".join((x["name"], x["seriesName"], x["description"], x["creator"])))), int(x["year"]) if x["year"].isdigit() else 0, x["seriesName"].lower(), x["season"], x["episodeNumber"]), reverse=True)
    counts = data.get("counts") or {}
    return {
        "schemaVersion": 1, "generatedAt": int(time.time()),
        "provider": "IPTV Nexus VOD API", "upstreamGeneratedAt": data.get("generated_at"),
        "stats": {"upstream": counts, "movies": {"published": len(movies)}, "series": {"published": len(episodes)}},
        "movieCount": len(movies), "seriesEpisodeCount": len(episodes),
        "movies": movies, "series": episodes
    }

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

def valid_series_year(value):
    # Satellite-broadcast series from every era are eligible; year is metadata only.
    return True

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
        title = text(md.get("title") or doc.get("title") or ident)
        if PROMO.search(title): return None
        title_year = re.search(r"\b(?:19|20)\d{2}\b", title)
        release_year = confirmed_release_year(md, title)
        # Movies from every era are eligible; year is metadata only.
        if kind == "series" and not valid_series_year(md.get("year") or doc.get("year")): return None
        if md.get("access-restricted-item") or BLOCK.search(" ".join(text(md.get(k)) for k in ("language","country","coverage","region","place","location","subject"))): return None
        tags = " ".join(text(md.get(k)) for k in ("subject","collection","type")).lower()
        if kind == "movies":
            categories = [doc.get("group", ""), md.get("subject", []), md.get("collection", [])]
            metadata_text = " ".join(text(md.get(k)) for k in ("description", "creator", "notes", "abstract"))
            if not valid_movie_candidate(md, title, metadata_text, categories): return None
        is_series = bool(re.search(r"television|classic_tv|classic tv|tv series|tv show|web series|serial|episodes|tvarchive|tvseries|community_tv", tags))
        if (kind == "series") != is_series: return None
        filename = choose_video(record.get("files"))
        if not filename: return None
        series_name = text(md.get("series_title") or md.get("series") or md.get("show") or md.get("program_title"))
        season_raw = text(md.get("season_number") or md.get("season") or "")
        episode_raw = text(md.get("episode_number") or md.get("episode") or "")
        if kind == "series" and (not series_name or not (season_raw.isdigit() or episode_raw.isdigit())): return None
        season = int(season_raw) if season_raw.isdigit() else 1
        episode = int(episode_raw) if episode_raw.isdigit() else 1
        encoded_file = "/".join(quote(part, safe="") for part in filename.split("/"))
        video = "https://archive.org/download/" + quote(ident, safe="") + "/" + encoded_file
        return {
            "id": ident, "name": title, "title": title, "kind": "movie" if kind == "movies" else "series",
            "url": video, "video": video, "poster": "https://archive.org/services/img/" + quote(ident, safe=""),
            "logo": "https://archive.org/services/img/" + quote(ident, safe=""),
            "description": text(md.get("description") or md.get("abstract") or md.get("notes"))[:1800],
            "year": str(release_year) if kind == "movies" else text(md.get("year") or md.get("date") or doc.get("year")), "releaseYear": release_year if kind == "movies" else None, "creator": text(md.get("creator") or doc.get("creator")),
            "license": text(md.get("licenseurl")), "licenseUrl": text(md.get("licenseurl")),
            "source": "archive", "sourceName": "Internet Archive",
            "sourceUrl": "https://archive.org/details/" + quote(ident, safe=""),
            "archiveSource": "https://archive.org/details/" + quote(ident, safe=""),
            "group": "مسلسلات" if kind == "series" else "أفلام",
            "addedAt": md.get("publicdate") or doc.get("publicdate") or md.get("date") or "",
            "seriesName": series_name, "season": season, "episodeNumber": episode,
            "episodeTitle": text(md.get("episode_title") or title),
        }
    except Exception:
        return None

def fallback_archive():
    results = {"movies": [], "series": []}
    stats = {}
    for kind, query in QUERIES.items():
        params = [("q", query), ("rows", "120"), ("page", "1"), ("output", "json"), ("sort[]", "-publicdate")]
        params += [("fl[]", field) for field in FIELDS]
        docs = request_json(API + "?" + urlencode(params)).get("response", {}).get("docs", [])
        found = []
        with ThreadPoolExecutor(max_workers=10) as pool:
            futures = [pool.submit(verify, doc, kind) for doc in docs]
            for future in as_completed(futures):
                item = future.result()
                if item: found.append(item)
        found.sort(key=lambda x: (x.get("year",""), x.get("name","")), reverse=True)
        results[kind] = found[:80 if kind == "movies" else 160]
        stats[kind] = {"searched": len(docs), "verified": len(found), "published": len(results[kind])}
    return {
        "schemaVersion": 1, "generatedAt": int(time.time()), "provider": "Internet Archive fallback",
        "stats": stats, "movieCount": len(results["movies"]), "seriesEpisodeCount": len(results["series"]),
        "movies": results["movies"], "series": results["series"]
    }



NEXONIC_VOD_PLAYLISTS = {
    "movies": "https://raw.githubusercontent.com/nexonic-technologies/nexonic-iptv/main/playlists/vod/movies.m3u",
    "series": "https://raw.githubusercontent.com/nexonic-technologies/nexonic-iptv/main/playlists/vod/series.m3u",
}
M3U_ATTR = re.compile(r'''([\w-]+)=(?:"([^"]*)"|'([^']*)'|([^\s,]*))''')

def request_text(url, timeout=50, max_bytes=40*1024*1024):
    req = Request(url, headers={"User-Agent":"ShashePlus-VOD-Catalog/1.0","Accept":"audio/x-mpegurl, text/plain, */*"})
    with urlopen(req, timeout=timeout) as response:
        if response.status != 200: raise RuntimeError(f"HTTP {response.status}")
        raw = response.read(max_bytes + 1)
        if len(raw) > max_bytes: raise RuntimeError("playlist too large")
        return raw.decode("utf-8-sig", errors="replace")

def parse_nexonic_playlist(raw, kind):
    docs = []
    meta = None
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF:"):
            attrs = {k:(a or b or c or "") for k,a,b,c in M3U_ATTR.findall(line)}
            display = line.rsplit(",", 1)[-1].strip()
            meta = {
                "identifier": "",
                "title": attrs.get("tvg-name") or display,
                "year": attrs.get("x-year") or "",
                "creator": attrs.get("creator") or "",
                "publicdate": attrs.get("publicdate") or "",
                "group": attrs.get("group-title") or "",
                "license_hint": attrs.get("x-licence") or "",
                "source_url": attrs.get("x-source") or "",
                "episode_number": "",
                "season_number": "1",
            }
            source = urlparse(meta["source_url"])
            if source.netloc.lower() not in ("archive.org", "www.archive.org") or not source.path.startswith("/details/"):
                meta = None
                continue
            meta["identifier"] = source.path.split("/details/", 1)[1].split("/", 1)[0]
            if kind == "series":
                title = meta["title"]
                match = re.search(r"(?i)\bs(\d{1,2})\s*e(\d{1,3})\b|\b(\d{1,2})x(\d{1,3})\b|(?:episode|ep\\.?|الحلقة)\s*#?\s*(\d{1,3})", title)
                if match:
                    if match.group(1):
                        meta["season_number"], meta["episode_number"] = match.group(1), match.group(2)
                    elif match.group(3):
                        meta["season_number"], meta["episode_number"] = match.group(3), match.group(4)
                    else:
                        meta["episode_number"] = match.group(5)
                else:
                    meta = None
                    continue
                meta["series_title"] = meta["group"] or title
        elif line.startswith("http://") or line.startswith("https://"):
            if meta:
                docs.append(meta)
            meta = None
    return docs

def from_nexonic():
    candidates = {"movies": [], "series": []}
    for kind, url in NEXONIC_VOD_PLAYLISTS.items():
        raw = request_text(url)
        if not raw.lstrip().upper().startswith("#EXTM3U"):
            raise ValueError(f"Nexonic {kind} feed is not M3U")
        parsed = parse_nexonic_playlist(raw, kind)
        # Keep a bounded, newest-first candidate set; each item is checked against
        # Internet Archive's own metadata before it can enter the app catalogue.
        parsed.sort(key=lambda x: (str(x.get("year") or ""), x["title"].lower()), reverse=True)
        candidates[kind] = parsed[:350 if kind == "movies" else 100]
    results = {"movies": [], "series": []}
    stats = {}
    for kind in ("movies", "series"):
        found = []
        with ThreadPoolExecutor(max_workers=12) as pool:
            futures = [pool.submit(verify, doc, kind) for doc in candidates[kind]]
            for future in as_completed(futures):
                item = future.result()
                if item:
                    item["sourceName"] = "Nexonic VOD • Internet Archive metadata verified"
                    found.append(item)
        seen = set()
        for item in found:
            key = item.get("id") or item.get("url")
            if key and key not in seen:
                seen.add(key)
                results[kind].append(item)
        results[kind].sort(key=lambda x: (str(x.get("addedAt") or ""), str(x.get("year") or ""), x.get("name", "").lower()), reverse=True)
        stats[kind] = {"candidates": len(candidates[kind]), "metadataVerified": len(results[kind]), "published": len(results[kind])}
    return {
        "schemaVersion": 1, "generatedAt": int(time.time()),
        "provider": "Nexonic public VOD playlists + Internet Archive metadata verification",
        "stats": stats, "movieCount": len(results["movies"]),
        "seriesEpisodeCount": len(results["series"]),
        "movies": results["movies"], "series": results["series"]
    }


YOUTUBE_FEED = "https://www.youtube.com/feeds/videos.xml?playlist_id="

def parse_youtube_playlist_feed(raw, playlist_id, template):
    """Turn a public publisher playlist Atom feed into in-app YouTube embeds."""
    root = ET.fromstring(raw)
    atom = "{http://www.w3.org/2005/Atom}"
    yt = "{http://www.youtube.com/xml/schemas/2015}"
    series_name = text(template.get("seriesName") or template.get("name") or template.get("title"))
    if not series_name:
        return []
    output = []
    for entry in root.findall(atom + "entry"):
        video_id = text(entry.findtext(yt + "videoId"))
        title = text(entry.findtext(atom + "title"))
        if not video_id or not title or PROMO.search(title):
            continue
        if re.search(r"(?i)\b(shorts?|trailer|teaser|promo|clip|preview|مقطع|إعلان|اعلان|تتر|مقدمة)\b", title):
            continue
        position = text(entry.findtext(yt + "position"))
        match = re.search(r"(?i)(?:الحلقة|episode|ep\.?|e)[\s:#：׃\-–—]*#?\s*(\d{1,3})|\bs\d{1,2}\s*e(\d{1,3})\b", title)
        if match:
            episode_number = int(match.group(1) or match.group(2))
        elif position.isdigit():
            episode_number = int(position)
        else:
            continue
        season = int(template.get("season") or 1)
        link = next((node.get("href") for node in entry.findall(atom + "link")
                     if node.get("rel") == "alternate" and node.get("href")), "")
        published = text(entry.findtext(atom + "published"))
        output.append({
            "id": "youtube-" + video_id,
            "name": title,
            "title": title,
            "kind": "series",
            "youtubeVideoId": video_id,
            "poster": "https://img.youtube.com/vi/" + video_id + "/hqdefault.jpg",
            "logo": "https://img.youtube.com/vi/" + video_id + "/hqdefault.jpg",
            "description": text(template.get("description")),
            "year": text(template.get("year")),
            "creator": text(template.get("creator") or template.get("sourceName")),
            "source": "youtube-official",
            "sourceName": text(template.get("sourceName") or "Official YouTube playlist"),
            "sourceUrl": "https://www.youtube.com/playlist?list=" + playlist_id,
            "group": text(template.get("group") or "مسلسلات"),
            "genres": template.get("genres") or ["دراما"],
            "country": text(template.get("country")),
            "language": text(template.get("language")),
            "seriesName": series_name,
            "season": season,
            "episodeNumber": episode_number,
            "episodeTitle": title,
            "publishedAt": published,
            "playbackMode": "youtube-embed",
            "url": link or ("https://www.youtube.com/watch?v=" + video_id),
        })
    return output

def from_official_youtube_playlists(seed):
    """Discover episode entries from public playlists supplied by official publishers."""
    templates = {}
    for item in seed.get("series", []) or []:
        source_url = text(item.get("sourceUrl"))
        playlist_id = text(item.get("youtubePlaylistId"))
        if not playlist_id:
            match = re.search(r"[?&]list=([A-Za-z0-9_-]+)", source_url)
            if not match:
                match = re.search(r"(?:^|[-_])(PL[A-Za-z0-9_-]+)", text(item.get("id")))
            if match:
                playlist_id = match.group(1)
        if not playlist_id:
            continue
        # Only public YouTube playlists already listed in the reviewed seed are followed.
        # No arbitrary sites, download endpoints, or protected streams.
        if not source_url.startswith("https://www.youtube.com/"):
            continue
        templates.setdefault(playlist_id, item)
    results, failures = [], 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(request_text, YOUTUBE_FEED + playlist_id, 25, 3 * 1024 * 1024): (playlist_id, template)
            for playlist_id, template in templates.items()
        }
        for future in as_completed(futures):
            playlist_id, template = futures[future]
            try:
                results.extend(parse_youtube_playlist_feed(future.result(), playlist_id, template))
            except Exception as exc:
                failures += 1
                print("Official YouTube playlist unavailable:", playlist_id, str(exc)[:160])
    return results, {"playlists": len(templates), "episodesDiscovered": len(results), "failed": failures}



OFFICIAL_CHANNELS = (
    {"channelId":"UCrIy5XTmRPwZPOlilXDWacA","channelName":"Maspero Drama","country":"مصر","language":"العربية"},
    {"channelId":"UCafWi4WXAkH2eT_0xEYMa_A","channelName":"ART TV Network","country":"مصر","language":"العربية"},
    {"channelId":"UColf1L4k9OVGwzuwNkzEOLg","channelName":"Maspero Zaman","country":"مصر","language":"العربية"},
    {"channelId":"UCSVSS5aSyHh7ChJlICx_Gkg","channelName":"El Sobky Production","country":"مصر","language":"العربية"},
    {"channelId":"UC39t9YJ_RzgKmmAkq19lhYw","channelName":"Rotana Cinema","country":"مصر","language":"العربية"},
    {"channelId":"UCgDOoM3UddKJZqrz455A_2Q","channelName":"Rotana Cinema KSA","country":"السعودية","language":"العربية"},
    {"channelId":"UCJY3eGNWSFRi5YnQiUyIgRA","channelName":"Rotana Classic","country":"السعودية","language":"العربية"},
    {"channelId":"UCeObuRp8DAS-ubBtXQRt0zg","channelName":"Misr International Films","country":"مصر","language":"العربية"},
)

def from_official_channel_uploads():
    """Add only clearly labelled full episodes and full movies from verified broadcaster channels."""
    atom = "{http://www.w3.org/2005/Atom}"
    yt = "{http://www.youtube.com/xml/schemas/2015}"
    movies, episodes, stats = [], [], {}
    for channel in OFFICIAL_CHANNELS:
        channel_id = channel["channelId"]
        feed_url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + channel_id
        try:
            root = ET.fromstring(request_text(feed_url, timeout=25, max_bytes=3*1024*1024))
            entries = root.findall(atom + "entry")
            added = 0
            for entry in entries:
                video_id = text(entry.findtext(yt + "videoId"))
                title = text(entry.findtext(atom + "title")).strip()
                published = text(entry.findtext(atom + "published"))
                if not video_id or not title or PROMO.search(title):
                    continue
                is_full = bool(re.search(r"(?i)(?:full\s*(?:episode|movie|film)|الحلقة\s*.*كاملة|حلقة\s*.*كاملة|فيلم\s*.*كامل|الفيلم\s*.*كامل)", title))
                # Maspero Zaman is the official Egyptian TV archive. Its numbered
                # "episode N of M" uploads are complete programme episodes, not teasers.
                if channel["channelName"] == "Maspero Zaman" and re.search(r"(?i)الحلقة\s*\d+\s*من\s*\d+", title):
                    is_full = True
                if not is_full:
                    continue
                link = "https://www.youtube.com/watch?v=" + video_id
                poster = "https://img.youtube.com/vi/" + video_id + "/hqdefault.jpg"
                episode_match = re.search(r"(?i)(?:episode|ep\.?|الحلقة|حلقة)\s*#?\s*(\d{1,3})", title)
                if episode_match:
                    episode_number = int(episode_match.group(1))
                    series_name = re.sub(r"(?i)(?:[-|:]?\s*(?:episode|ep\.?|الحلقة|حلقة)\s*#?\s*\d{1,3}).*$", "", title).strip(" -|:")
                    series_name = re.sub(r"(?i)\bfull\b.*$", "", series_name).strip(" -|:")
                    if not series_name:
                        continue
                    episodes.append({
                        "id":"official-channel-" + video_id,"name":title,"title":title,"kind":"series",
                        "youtubeVideoId":video_id,"url":link,"poster":poster,"logo":poster,
                        "description":"حلقة كاملة منشورة على القناة الرسمية للناشر.",
                        "year":"","creator":channel["channelName"],"source":"youtube-official-channel",
                        "sourceName":channel["channelName"],"sourceUrl":"https://www.youtube.com/channel/" + channel_id,
                        "group":"دراما","genres":["دراما"],"country":channel["country"],"language":channel["language"],
                        "seriesName":series_name,"season":1,"episodeNumber":episode_number,
                        "episodeTitle":title,"publishedAt":published,"playbackMode":"youtube-embed"
                    })
                    added += 1
                elif re.search(r"(?i)(?:full\s*(?:movie|film)|فيلم\s*.*كامل|الفيلم\s*.*كامل)", title):
                    movies.append({
                        "id":"official-channel-" + video_id,"name":title,"title":title,"kind":"movie",
                        "youtubeVideoId":video_id,"url":link,"poster":poster,"logo":poster,
                        "description":"فيلم كامل منشور على القناة الرسمية للناشر.",
                        "year":"","creator":channel["channelName"],"source":"youtube-official-channel",
                        "sourceName":channel["channelName"],"sourceUrl":"https://www.youtube.com/channel/" + channel_id,
                        "group":"أفلام","genres":["دراما"],"country":channel["country"],"language":channel["language"],
                        "publishedAt":published,"playbackMode":"youtube-embed"
                    })
                    added += 1
            stats[channel["channelName"]] = {"feedEntries":len(entries),"published":added,"status":"ok"}
        except Exception as exc:
            stats[channel["channelName"]] = {"published":0,"status":"unavailable","error":str(exc)[:180]}

    # Curated full-length uploads verified on the rights-holder's own YouTube channel.
    # These are individual films/episodes, not platform or source-category shortcuts.
    curated_movies = [
        {"videoId":"14K1-yJlTTc","title":"فيلم تتح كامل بصيغة HD - بطولة محمد سعد","channelId":"UC39t9YJ_RzgKmmAkq19lhYw","channelName":"Rotana Cinema","country":"مصر","genre":"كوميديا","publishedAt":"2026-07-08T00:00:00Z"},
        {"videoId":"ODqIMm7Z1NM","title":"الفيلم الكوميدي تيته رهيبة - محمد هنيدي","channelId":"UC39t9YJ_RzgKmmAkq19lhYw","channelName":"Rotana Cinema","country":"مصر","genre":"كوميديا","publishedAt":"2026-06-25T00:00:00Z"},
    ]
    for item in curated_movies:
        video_id = item["videoId"]
        if any(x.get("youtubeVideoId") == video_id for x in movies):
            continue
        link = "https://www.youtube.com/watch?v=" + video_id
        poster = "https://img.youtube.com/vi/" + video_id + "/hqdefault.jpg"
        movies.append({
            "id":"official-channel-" + video_id,"name":item["title"],"title":item["title"],"kind":"movie",
            "youtubeVideoId":video_id,"url":link,"poster":poster,"logo":poster,
            "description":"فيلم كامل منشور على القناة الرسمية لصاحب الحقوق.",
            "year":"","creator":item["channelName"],"source":"youtube-official-channel",
            "sourceName":item["channelName"],"sourceUrl":"https://www.youtube.com/channel/"+item["channelId"],
            "group":"أفلام • "+item["genre"],"genres":[item["genre"]],"country":item["country"],"language":"العربية",
            "publishedAt":item["publishedAt"],"playbackMode":"youtube-embed"
        })

    curated_episodes = [
        {"videoId":"D6XC-kyF5AQ","title":"بنت اسمها ذات - الحلقة 1","seriesName":"بنت اسمها ذات","episodeNumber":1,"channelId":"UCeObuRp8DAS-ubBtXQRt0zg","channelName":"Misr International Films"},
        {"videoId":"3yo3-szBb8M","title":"بنت اسمها ذات - الحلقة 2","seriesName":"بنت اسمها ذات","episodeNumber":2,"channelId":"UCeObuRp8DAS-ubBtXQRt0zg","channelName":"Misr International Films"},
    ]
    for item in curated_episodes:
        video_id = item["videoId"]
        if any(x.get("youtubeVideoId") == video_id for x in episodes):
            continue
        link = "https://www.youtube.com/watch?v=" + video_id
        poster = "https://img.youtube.com/vi/" + video_id + "/hqdefault.jpg"
        episodes.append({
            "id":"official-channel-" + video_id,"name":item["title"],"title":item["title"],"kind":"series",
            "youtubeVideoId":video_id,"url":link,"poster":poster,"logo":poster,
            "description":"حلقة كاملة منشورة على القناة الرسمية لشركة الإنتاج.",
            "year":"2013","creator":item["channelName"],"source":"youtube-official-channel",
            "sourceName":item["channelName"],"sourceUrl":"https://www.youtube.com/channel/"+item["channelId"],
            "group":"دراما مصرية","genres":["دراما"],"country":"مصر","language":"العربية",
            "seriesName":item["seriesName"],"season":1,"episodeNumber":item["episodeNumber"],
            "episodeTitle":item["title"],"playbackMode":"youtube-embed"
        })

    stats["Curated rights-holder full-length uploads"] = {
        "movies":len(curated_movies),"episodes":len(curated_episodes),"status":"ok"
    }
    return {"schemaVersion":1,"generatedAt":int(time.time()),"provider":"Verified broadcaster YouTube uploads",
            "stats":{"channels":stats},"movieCount":len(movies),"seriesEpisodeCount":len(episodes),
            "movies":movies,"series":episodes}


def from_wikimedia_commons():
    """Discover open video works from Commons, checking each file licence."""
    # Keep Commons focused on actual films. Broad documentary searches return
    # unrelated personal, medical and topical recordings, so do not index them.
    queries = ['filemime:video/mp4 "feature film"', 'filemime:video/mp4 "short film"',
               'filemime:video/mp4 "animated film"', 'filemime:video/mp4 "silent film"',
               'filemime:video/webm "feature film"', 'filemime:video/webm "silent film"']
    found = {}
    for query in queries:
        params = urlencode({"action":"query","generator":"search","gsrsearch":query,
                            "gsrnamespace":"6","gsrlimit":"50","prop":"imageinfo",
                            "iiprop":"url|extmetadata","format":"json"})
        try:
            pages = (request_json("https://commons.wikimedia.org/w/api.php?" + params, timeout=30)
                     .get("query", {}).get("pages", {}) or {}).values()
        except Exception as exc:
            print("Wikimedia Commons search unavailable:", str(exc)[:160])
            continue
        for page in pages:
            title = text(page.get("title")).replace("File:", "").strip()
            infos = page.get("imageinfo") or []
            if not title or not infos: continue
            info = infos[0]; meta = info.get("extmetadata") or {}
            license_name = text((meta.get("LicenseShortName") or {}).get("value"))
            license_url = text((meta.get("LicenseUrl") or {}).get("value"))
            artist = text((meta.get("Artist") or {}).get("value"))
            desc = text((meta.get("ImageDescription") or {}).get("value"))
            lic = (license_name + " " + license_url).lower()
            if not re.search(r"\bcc\s*by(?:-sa)?\b|creative commons.*(by|attribution)|public domain|cc0", lic): continue
            if re.search(r"\b(by-nc|noncommercial|by-nd|no derivatives)\b", lic): continue
            url = text(info.get("url"))
            if not url.startswith("https://upload.wikimedia.org/") or not re.search(r"\.(?:mp4|webm|ogv)(?:$|\?)", url, re.I): continue
            combined = title + " " + re.sub(r"<[^>]+>", " ", desc)
            # Exclude personal/medical/sexual recordings and non-film clips.
            if re.search(r"\b(anatomy|foreskin|genital|penis|vagina|sexual|sex education|restoration progress|medical procedure|surgery|intimate)\b", combined, re.I): continue
            if PROMO.search(title) or re.search(r"\b(trailer|teaser|clip|excerpt|sample|preview|test footage|lecture|interview|webinar|tutorial)\b", combined, re.I): continue
            duration_text = text((meta.get("Duration") or {}).get("value"))
            dm = re.search(r"(?:(\d+):)?(\d{1,2}):(\d{2})", duration_text)
            # Require a known runtime of at least ten minutes; missing duration
            # is not enough evidence that a result is a complete film.
            if not dm: continue
            seconds = int(dm.group(1) or 0)*3600 + int(dm.group(2))*60 + int(dm.group(3))
            if seconds < 600: continue
            if not re.search(r"\b(feature film|short film|animated film|silent film|film \(\d{4}\))\b", combined, re.I): continue
            identity = text(page.get("pageid")) or url
            found[identity] = {
                "id":"commons-" + str(identity), "name":title, "title":title, "kind":"movie",
                "url":url, "video":url, "poster":text(info.get("thumburl") or ""),
                "logo":text(info.get("thumburl") or ""),
                "description":re.sub(r"<[^>]+>", " ", desc)[:1800],
                "year":str(confirmed_release_year({}, title)),
                "creator":re.sub(r"<[^>]+>", " ", artist)[:500],
                "license":license_name, "licenseUrl":license_url,
                "source":"wikimedia-commons", "sourceName":"Wikimedia Commons",
                "sourceUrl":text(info.get("descriptionurl")),
                "group":"أفلام ووثائقيات", "genres":["وثائقي"]
            }
    return {"schemaVersion":1,"generatedAt":int(time.time()),"provider":"Wikimedia Commons open media",
            "stats":{"movies":{"searchedQueries":len(queries),"published":len(found)}},
            "movieCount":len(found),"seriesEpisodeCount":0,"movies":list(found.values()),"series":[]}



def from_library_of_congress():
    """Find digitized films with explicit public-domain/no-known-restrictions status."""
    queries = ["documentary", "animation", "silent film"]
    summaries = {}
    for query in queries:
        params = urlencode({"q":query,"fo":"json","c":"15","at":"results"})
        try:
            results = request_json("https://www.loc.gov/film-and-videos/?" + params, timeout=18).get("results", [])
        except Exception as exc:
            print("Library of Congress search unavailable:", str(exc)[:160])
            continue
        for summary in results:
            item_url = text(summary.get("id") or "")
            if item_url.startswith(("http://www.loc.gov/item/","https://www.loc.gov/item/")):
                summaries[item_url.replace("http://","https://").rstrip("/")] = summary

    def inspect(summary):
        item_url = text(summary.get("id") or "").replace("http://","https://").rstrip("/")
        try:
            detail = request_json(item_url + "/?fo=json", timeout=18)
            md = detail.get("item") or {}
            rights = " ".join(text(md.get(k)) for k in ("rights_advisory","rights","rights_information","access_advisory")).lower()
            if not (("no known restrictions" in rights) or ("public domain" in rights) or ("no copyright" in rights)):
                return None
            if md.get("access_restricted") or BLOCK.search(" ".join(text(md.get(k)) for k in ("language","location","subject"))):
                return None
            title = text(md.get("title") or summary.get("title")).strip()
            if not title or PROMO.search(title):
                return None
            metadata_text = " ".join(text(md.get(k)) for k in ("summary", "description", "notes", "abstract"))
            if not valid_movie_candidate(md, title, metadata_text, ["documentary", "animation", "silent film"]):
                return None
            resources = detail.get("resources") or []
            candidates = []
            def collect_video_urls(node):
                if isinstance(node, dict):
                    for key in ("video","video_stream","download","filename","url"):
                        value = text(node.get(key))
                        mime = text(node.get("mimetype") or node.get("mime_type")).lower()
                        if value.startswith("https://") and (key in ("video","video_stream") or "video" in mime):
                            candidates.append(value)
                    for value in node.values():
                        if isinstance(value, (dict,list)):
                            collect_video_urls(value)
                elif isinstance(node, list):
                    for value in node:
                        collect_video_urls(value)
            collect_video_urls(resources)
            candidates = list(dict.fromkeys(u for u in candidates if "tile.loc.gov" in u or "loc.gov" in u))
            if not candidates:
                return None
            video = next((u for u in candidates if u.lower().endswith((".mp4",".m4v"))), candidates[0])
            poster_value = md.get("image_url") or ""
            poster = text(poster_value[0] if isinstance(poster_value,list) and poster_value else poster_value)
            ident = re.search(r"/item/([^/?]+)", item_url)
            if not ident:
                return None
            release_year = confirmed_release_year(md,title)
            return {
                "id":"loc-" + ident.group(1),"name":title,"title":title,"kind":"movie",
                "url":video,"video":video,"poster":poster,"logo":poster,
                "description":text(md.get("summary") or md.get("description"))[:1800],
                "year":str(release_year) if release_year else "",
                "creator":text(md.get("contributors") or md.get("creator")),
                "license":"Library of Congress: No known restrictions / public domain",
                "licenseUrl":item_url,"source":"library-of-congress","sourceName":"Library of Congress",
                "sourceUrl":item_url,"group":"أفلام ووثائقيات","genres":["وثائقي"],
                "country":"الولايات المتحدة"
            }
        except Exception as exc:
            print("Library of Congress item skipped:", item_url, str(exc)[:120])
            return None

    found = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(inspect, summary) for summary in summaries.values()]
        for future in as_completed(futures):
            item = future.result()
            if item:
                found[item["id"]] = item
    return {"schemaVersion":1,"generatedAt":int(time.time()),"provider":"Library of Congress digitized films",
            "stats":{"movies":{"searchedItems":len(summaries),"published":len(found)}},
            "movieCount":len(found),"seriesEpisodeCount":0,"movies":list(found.values()),"series":[]}

def from_nasa_media():
    """Collect long-form videos from NASA's public media library, excluding short clips."""
    queries = ["NASA documentary", "Apollo documentary", "space documentary film",
               "NASA history film", "Earth science documentary"]
    found = {}
    for query in queries:
        try:
            data = request_json("https://images-api.nasa.gov/search?" +
                                urlencode({"q":query,"media_type":"video","page_size":"100"}), timeout=30)
            items = (data.get("collection") or {}).get("items") or []
        except Exception as exc:
            print("NASA media search unavailable:", str(exc)[:160])
            continue
        for item in items:
            rows = item.get("data") or []
            if not rows: continue
            md = rows[0]; title = text(md.get("title")).strip(); nasa_id = text(md.get("nasa_id"))
            if not title or not nasa_id or PROMO.search(title): continue
            duration = md.get("duration")
            try: duration = float(duration)
            except (TypeError, ValueError): duration = 0
            if duration and duration < 600: continue
            if not duration and not re.search(r"\b(full|documentary|feature|film)\b", title, re.I): continue
            try:
                assets = request_json("https://images-api.nasa.gov/asset/" + quote(nasa_id, safe=""),
                                      timeout=25).get("collection", {}).get("items", [])
            except Exception:
                continue
            videos = [text(x.get("href")) for x in assets
                      if re.search(r"\.(?:mp4|mov|m4v)(?:$|\?)", text(x.get("href")), re.I)]
            if not videos: continue
            videos.sort(key=lambda u: ("1080" in u or "large" in u, len(u)), reverse=True)
            poster = text(item.get("links", [{}])[0].get("href")) if item.get("links") else ""
            found[nasa_id] = {
                "id":"nasa-" + nasa_id,"name":title,"title":title,"kind":"movie",
                "url":videos[0].replace("http://", "https://"),"video":videos[0].replace("http://", "https://"),"poster":poster,"logo":poster,
                "description":text(md.get("description"))[:1800],
                "year":str(confirmed_release_year({}, title)) if confirmed_release_year({}, title) else "","creator":text(md.get("center") or "NASA"),
                "license":"NASA public media; review NASA usage guidance",
                "licenseUrl":"https://www.nasa.gov/nasa-brand-center/images-and-media/",
                "source":"nasa-media","sourceName":"NASA Image and Video Library",
                "sourceUrl":"https://images.nasa.gov/details/" + nasa_id,
                "group":"وثائقي، علوم وفضاء","genres":["وثائقي","علوم"],
                "country":"الولايات المتحدة"
            }
    return {"schemaVersion":1,"generatedAt":int(time.time()),"provider":"NASA public media library",
            "stats":{"movies":{"searchedQueries":len(queries),"published":len(found)}},
            "movieCount":len(found),"seriesEpisodeCount":0,"movies":list(found.values()),"series":[]}


def main():
    # Keep reviewed publisher-hosted uploads and open movies in the seed, then
    # expand only from feeds whose individual Archive.org records are checked
    # directly for CC BY / CC BY-SA / Public Domain licensing.
    seed_path = Path(__file__).resolve().parents[1] / "catalog" / "vod-approved-seed.json"
    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    movies = list(seed.get("movies", []))
    episodes = list(seed.get("series", []))
    source_stats = {}

    youtube_episodes, youtube_stats = from_official_youtube_playlists(seed)
    episodes.extend(youtube_episodes)
    source_stats["Curated YouTube playlists (public RSS; embedded playback)"] = {
        "movies": 0, "episodes": len(youtube_episodes), "playlists": youtube_stats["playlists"],
        "failed": youtube_stats["failed"], "status": "ok" if youtube_stats["playlists"] > youtube_stats["failed"] else "unavailable"
    }

    official_channel_catalog = from_official_channel_uploads()
    movies.extend(official_channel_catalog.get("movies", []))
    episodes.extend(official_channel_catalog.get("series", []))
    source_stats["Verified broadcaster channel uploads (full episodes only)"] = {
        "movies": official_channel_catalog.get("movieCount", 0),
        "episodes": official_channel_catalog.get("seriesEpisodeCount", 0),
        "channels": official_channel_catalog.get("stats", {}).get("channels", {})
    }

    collectors = (
        ("Nexonic VOD (Archive metadata checked)", from_nexonic),
        ("Internet Archive search (item metadata checked)", fallback_archive),
        ("Wikimedia Commons (per-file open licence checked)", from_wikimedia_commons),
        ("NASA public media library (long-form videos)", from_nasa_media),
        ("Library of Congress (rights-advisory checked)", from_library_of_congress),
    )
    # Run independent providers together so one slow archive cannot block every other feed.
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(collector): source_name for source_name, collector in collectors}
        for future in as_completed(futures):
            source_name = futures[future]
            try:
                collected = future.result()
                new_movies = collected.get("movies", []) or []
                new_episodes = collected.get("series", []) or []
                movies.extend(new_movies)
                episodes.extend(new_episodes)
                source_stats[source_name] = {
                    "movies": len(new_movies),
                    "episodes": len(new_episodes),
                    "status": "ok",
                }
            except Exception as exc:
                # A temporary upstream outage must not erase the last reviewed seed.
                source_stats[source_name] = {
                    "movies": 0,
                    "episodes": 0,
                    "status": "unavailable",
                    "error": str(exc)[:240],
                }
                print("VOD source unavailable:", source_name, str(exc)[:240])

    def unique(items):
        result, seen = [], set()
        for item in items:
            key = text(item.get("id") or item.get("youtubeVideoId") or item.get("url"))
            video_key = text(item.get("youtubeVideoId") or item.get("url") or item.get("video"))
            if not key or key in seen or (video_key and video_key in seen):
                continue
            seen.add(key)
            if video_key:
                seen.add(video_key)
            result.append(item)
        return result

    movies = deduplicate_movie_titles(unique(movies))
    episodes = unique(episodes)
    payload = {
        "schemaVersion": 1,
        "generatedAt": int(time.time()),
        "provider": "Shashe Plus reviewed official uploads + verified open-licence VOD feeds",
        "note": "Publisher uploads are reviewed individually. Automatically discovered Archive items are included only after checking the individual Archive.org metadata for an allowed CC BY, CC BY-SA or Public Domain licence and a playable media file. Unverified upstream licence labels are not accepted.",
        "stats": {
            "sources": source_stats,
            "movies": {"published": len(movies), "source": "Reviewed Arabic rights-holder uploads, Blender Open Movies and Archive metadata-verified feeds"},
            "series": {"published": len(episodes), "source": "Official broadcaster uploads, SideWays and Archive metadata-verified feeds"}
        },
        "movieCount": len(movies),
        "seriesEpisodeCount": len(episodes),
        "movies": movies,
        "series": episodes
    }
    write_catalog(payload)
    print("Published reviewed VOD catalogue:", json.dumps(payload["stats"], ensure_ascii=False))



if __name__ == "__main__":
    main()
# Publisher-approved YouTube embeds are maintained in catalog/vod-approved-seed.json.
