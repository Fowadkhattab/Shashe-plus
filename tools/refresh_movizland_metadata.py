#!/usr/bin/env python3
"""Build a Movizland-inspired discovery catalogue from TMDB metadata only.
No Movizland pages, embedded players, or video streams are collected.
"""
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TOKEN = os.environ.get("TMDB_READ_ACCESS_TOKEN", "").strip()
if not TOKEN:
    raise SystemExit("Missing TMDB_READ_ACCESS_TOKEN secret")
API = "https://api.themoviedb.org/3"
OUT = Path("catalog/movizland-discovery.json")
LANG = "ar"

MOVIE_GENRES = {28:"أكشن",12:"مغامرة",16:"رسوم متحركة",35:"كوميديا",80:"جريمة",99:"وثائقي",18:"دراما",10751:"عائلي",14:"فانتازيا",36:"تاريخي",27:"رعب",10402:"موسيقي",9648:"غموض",10749:"رومانسي",878:"خيال علمي",10770:"فيلم تلفزيوني",53:"إثارة",10752:"حربي",37:"غربي"}
TV_GENRES = {10759:"أكشن ومغامرة",16:"رسوم متحركة",35:"كوميديا",80:"جريمة",99:"وثائقي",18:"دراما",10751:"عائلي",10762:"أطفال",9648:"غموض",10763:"أخبار",10764:"واقعي",10765:"خيال علمي وفانتازيا",10766:"دراما تلفزيونية",10767:"حواري",10768:"حرب وسياسة",37:"غربي"}

def api(path, params):
    query = urllib.parse.urlencode(params)
    req = urllib.request.Request(API + path + "?" + query, headers={
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/json",
        "User-Agent": "ShashePlus-Catalog/1.0"
    })
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return json.load(response)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)

def fetch_kind(kind, sort_by, pages):
    path = "/discover/movie" if kind == "movie" else "/discover/tv"
    results = []
    for page in range(1, pages + 1):
        data = api(path, {
            "language": LANG, "sort_by": sort_by, "page": page,
            "include_adult": "false", "include_video": "false",
            "vote_count.gte": 1
        })
        results.extend(data.get("results", []))
        if page >= int(data.get("total_pages", 1)):
            break
        time.sleep(0.15)
    return results

def normalize(item, kind, added_at):
    title = item.get("title") or item.get("name") or item.get("original_title") or item.get("original_name")
    if not title:
        return None
    ids = MOVIE_GENRES if kind == "movie" else TV_GENRES
    genre_names = [ids[x] for x in item.get("genre_ids", []) if x in ids]
    countries = item.get("origin_country", []) or []
    date = item.get("release_date") or item.get("first_air_date") or ""
    year = date[:4] if len(date) >= 4 else ""
    tmdb_id = item.get("id")
    return {
        "tmdbId": tmdb_id, "title": title, "kind": kind,
        "overview": item.get("overview", ""),
        "posterPath": item.get("poster_path", ""),
        "backdropPath": item.get("backdrop_path", ""),
        "year": year, "releaseDate": date,
        "originalLanguage": item.get("original_language", ""),
        "countries": countries, "genres": genre_names,
        "popularity": item.get("popularity", 0),
        "voteAverage": item.get("vote_average", 0),
        "numberOfSeasons": item.get("number_of_seasons", 0),
        "numberOfEpisodes": item.get("number_of_episodes", 0),
        "tmdbUrl": "https://www.themoviedb.org/" + ("movie/" if kind == "movie" else "tv/") + str(tmdb_id),
        "addedAt": added_at
    }

def main():
    generated = datetime.now(timezone.utc).isoformat()
    catalog = {"schemaVersion": 2, "provider": "TMDB metadata discovery", "generatedAt": generated,
               "note": "Metadata and artwork only. No Movizland page scraping and no video or stream URLs. Playback requires an independently rights-cleared provider.",
               "movies": [], "series": []}
    for kind in ("movie", "series"):
        # Broad popularity discovery plus recent-release discovery, merged without duplicates.
        raw = fetch_kind(kind, "popularity.desc", 10)
        date_sort = "primary_release_date.desc" if kind == "movie" else "first_air_date.desc"
        raw += fetch_kind(kind, date_sort, 6)
        seen = set()
        normalized = []
        for item in raw:
            ident = item.get("id")
            if not ident or ident in seen:
                continue
            seen.add(ident)
            value = normalize(item, kind, generated)
            if value:
                normalized.append(value)
        normalized.sort(key=lambda x: (x.get("popularity", 0), x.get("releaseDate", "")), reverse=True)
        catalog["movies" if kind == "movie" else "series"] = normalized
    catalog["movieCount"] = len(catalog["movies"])
    catalog["seriesCount"] = len(catalog["series"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Movizland-style TMDB metadata catalogue: {catalog['movieCount']} movies, {catalog['seriesCount']} series")
if __name__ == "__main__":
    main()
