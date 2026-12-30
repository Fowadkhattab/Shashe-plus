#!/usr/bin/env python3
"""Build a TMDB discovery catalogue for Shashe Plus.
Metadata/artwork only: no Movizland scraping, embedded players, or streams.
"""
import json
import os
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

TOKEN = os.environ.get("TMDB_READ_ACCESS_TOKEN", "").strip()
if not TOKEN:
    raise SystemExit("Missing TMDB_READ_ACCESS_TOKEN secret")
API = "https://api.themoviedb.org/3"
OUT = Path("catalog/movizland-discovery.json")
EPISODE_DIR = Path("catalog/movizland-series-episodes")
LANG = "ar"
DETAIL_WORKERS = 8
PREVIOUS_ADDED_AT = {}

MOVIE_GENRES = {28:"أكشن",12:"مغامرة",16:"رسوم متحركة",35:"كوميديا",80:"جريمة",99:"وثائقي",18:"دراما",10751:"عائلي",14:"فانتازيا",36:"تاريخي",27:"رعب",10402:"موسيقي",9648:"غموض",10749:"رومانسي",878:"خيال علمي",10770:"فيلم تلفزيوني",53:"إثارة",10752:"حربي",37:"غربي"}
TV_GENRES = {10759:"أكشن ومغامرة",16:"رسوم متحركة",35:"كوميديا",80:"جريمة",99:"وثائقي",18:"دراما",10751:"عائلي",10762:"أطفال",9648:"غموض",10763:"أخبار",10764:"واقعي",10765:"خيال علمي وفانتازيا",10766:"دراما تلفزيونية",10767:"حواري",10768:"حرب وسياسة",37:"غربي"}

def api(path, params):
    query = urllib.parse.urlencode(params)
    req = urllib.request.Request(API + path + "?" + query, headers={
        "Authorization": "Bearer " + TOKEN, "Accept": "application/json",
        "User-Agent": "ShashePlus-Catalog/1.1"
    })
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=35) as response:
                return json.load(response)
        except Exception:
            if attempt == 4:
                raise
            time.sleep(min(2 ** attempt, 12))

def fetch_kind(kind, sort_by, pages):
    path = "/discover/movie" if kind == "movie" else "/discover/tv"
    results = []
    for page in range(1, pages + 1):
        data = api(path, {"language": LANG, "sort_by": sort_by, "page": page,
                          "include_adult": "false", "include_video": "false",
                          "vote_count.gte": 1})
        results.extend(data.get("results", []))
        if page >= int(data.get("total_pages", 1)):
            break
        time.sleep(0.12)
    return results

def normalize(item, kind, added_at):
    title = item.get("title") or item.get("name") or item.get("original_title") or item.get("original_name")
    if not title:
        return None
    ids = MOVIE_GENRES if kind == "movie" else TV_GENRES
    genre_names = [ids[x] for x in item.get("genre_ids", []) if x in ids]
    date = item.get("release_date") or item.get("first_air_date") or ""
    tmdb_id = item.get("id")
    return {
        "tmdbId": tmdb_id, "title": title, "kind": kind,
        "overview": item.get("overview", ""),
        "posterPath": item.get("poster_path", ""),
        "backdropPath": item.get("backdrop_path", ""),
        "year": date[:4] if len(date) >= 4 else "", "releaseDate": date,
        "originalLanguage": item.get("original_language", ""),
        "countries": item.get("origin_country", []) or [],
        "genres": genre_names, "popularity": item.get("popularity", 0),
        "voteAverage": item.get("vote_average", 0),
        "numberOfSeasons": item.get("number_of_seasons", 0),
        "numberOfEpisodes": item.get("number_of_episodes", 0),
        "tmdbUrl": "https://www.themoviedb.org/" + ("movie/" if kind == "movie" else "tv/") + str(tmdb_id),
        "addedAt": PREVIOUS_ADDED_AT.get((kind, tmdb_id), added_at)
    }

def enrich_detail(item, kind):
    """Fill detail-only fields (countries, seasons/episodes, Arabic synopsis)."""
    try:
        detail = api("/" + ("movie/" if kind == "movie" else "tv/") + str(item["tmdbId"]),
                     {"language": LANG})
        country_names = [x.get("name") for x in detail.get("production_countries", []) if x.get("name")]
        if not country_names and kind == "series":
            country_names = detail.get("origin_country", []) or []
        if country_names:
            item["countries"] = country_names
        if not item.get("overview"):
            item["overview"] = detail.get("overview", "") or ""
            # Some titles have no Arabic synopsis. Try the original language,
            # then English, without replacing an available Arabic synopsis.
            for fallback_language in (item.get("originalLanguage", ""), "en-US"):
                if item["overview"] or not fallback_language or fallback_language == LANG:
                    continue
                try:
                    translated = api("/" + ("movie/" if kind == "movie" else "tv/") + str(item["tmdbId"]),
                                     {"language": fallback_language})
                    item["overview"] = translated.get("overview", "") or ""
                except Exception:
                    pass
        if not item.get("posterPath"):
            item["posterPath"] = detail.get("poster_path", "") or ""
        if not item.get("backdropPath"):
            item["backdropPath"] = detail.get("backdrop_path", "") or ""
        detail_genres = [x.get("name") for x in detail.get("genres", []) if x.get("name")]
        if detail_genres:
            item["genres"] = detail_genres
        if kind == "series":
            item["numberOfSeasons"] = detail.get("number_of_seasons", item.get("numberOfSeasons", 0)) or 0
            item["numberOfEpisodes"] = detail.get("number_of_episodes", item.get("numberOfEpisodes", 0)) or 0
            season_rows = []
            for season in detail.get("seasons", []):
                season_number = season.get("season_number")
                if season_number is None:
                    continue
                try:
                    season_data = api("/tv/" + str(item["tmdbId"]) + "/season/" + str(season_number),
                                      {"language": LANG})
                    all_episodes = season_data.get("episodes", [])
                    # Keep the catalogue lightweight. Preserve the true episode total,
                    # but include the first 30 episode records per season for browsing.
                    episodes = []
                    for ep in all_episodes[:30]:
                        episodes.append({
                            "seasonNumber": season_number,
                            "episodeNumber": ep.get("episode_number", 0),
                            "name": ep.get("name", "") or "",
                            "overview": ep.get("overview", "") or "",
                            "airDate": ep.get("air_date", "") or "",
                            "stillPath": ep.get("still_path", "") or "",
                            "runtime": ep.get("runtime", 0) or 0
                        })
                    season_rows.append({
                        "seasonNumber": season_number,
                        "name": season_data.get("name", season.get("name", "")) or "",
                        "overview": season_data.get("overview", "") or "",
                        "posterPath": season_data.get("poster_path", "") or "",
                        "airDate": season_data.get("air_date", "") or "",
                        "episodeCount": season.get("episode_count", len(all_episodes)) or len(all_episodes),
                        "episodesTruncated": len(all_episodes) > len(episodes),
                        "episodes": episodes
                    })
                except Exception as exc:
                    print("Season lookup failed for", item.get("tmdbId"), season_number, str(exc)[:120])
                    season_rows.append({
                        "seasonNumber": season_number,
                        "name": season.get("name", "") or "",
                        "overview": season.get("overview", "") or "",
                        "posterPath": season.get("poster_path", "") or "",
                        "airDate": season.get("air_date", "") or "",
                        "episodeCount": season.get("episode_count", 0) or 0,
                        "episodes": []
                    })
            item["seasons"] = season_rows
        return item
    except Exception as exc:
        item["detailLookup"] = "unavailable"
        print("Detail lookup failed for", kind, item.get("tmdbId"), str(exc)[:160])
        return item

def main():
    global PREVIOUS_ADDED_AT
    generated = datetime.now(timezone.utc).isoformat()
    if OUT.exists():
        try:
            previous = json.loads(OUT.read_text(encoding="utf-8"))
            for kind_key in ("movies", "series"):
                kind = "movie" if kind_key == "movies" else "series"
                for record in previous.get(kind_key, []):
                    if record.get("tmdbId") and record.get("addedAt"):
                        PREVIOUS_ADDED_AT[(kind, record["tmdbId"])] = record["addedAt"]
        except Exception as exc:
            print("Could not preserve previous addedAt values:", str(exc)[:160])
    catalog = {"schemaVersion": 3, "provider": "TMDB metadata discovery", "generatedAt": generated,
               "note": "TMDB metadata and artwork only. Movizland is used only as a taxonomy reference; no Movizland pages, players, or streams are collected. Playback requires an independently rights-cleared provider.",
               "movies": [], "series": []}
    for kind in ("movie", "series"):
        raw = fetch_kind(kind, "popularity.desc", 10)
        date_sort = "primary_release_date.desc" if kind == "movie" else "first_air_date.desc"
        raw += fetch_kind(kind, date_sort, 6)
        seen, normalized = set(), []
        for item in raw:
            ident = item.get("id")
            if not ident or ident in seen:
                continue
            seen.add(ident)
            value = normalize(item, kind, generated)
            if value:
                normalized.append(value)
        normalized.sort(key=lambda x: (x.get("popularity", 0), x.get("releaseDate", "")), reverse=True)
        print("Enriching", len(normalized), kind, "records with detail metadata")
        with ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as pool:
            futures = [pool.submit(enrich_detail, item, kind) for item in normalized]
            enriched = [future.result() for future in as_completed(futures)]
        enriched.sort(key=lambda x: (x.get("popularity", 0), x.get("releaseDate", "")), reverse=True)
        if kind == "series":
            EPISODE_DIR.mkdir(parents=True, exist_ok=True)
            for stale_file in EPISODE_DIR.glob("*.json"):
                stale_file.unlink()
            for item in enriched:
                seasons = item.pop("seasons", []) or []
                episode_file = EPISODE_DIR / (str(item["tmdbId"]) + ".json")
                episode_payload = {
                    "schemaVersion": 1,
                    "tmdbId": item["tmdbId"],
                    "seriesName": item.get("title", ""),
                    "generatedAt": generated,
                    "seasons": seasons
                }
                episode_file.write_text(
                    json.dumps(episode_payload, ensure_ascii=False, separators=(",", ":")) + "\n",
                    encoding="utf-8"
                )
                item["seasons"] = [{
                    "seasonNumber": season.get("seasonNumber", 0),
                    "name": season.get("name", ""),
                    "overview": season.get("overview", ""),
                    "posterPath": season.get("posterPath", ""),
                    "airDate": season.get("airDate", ""),
                    "episodeCount": season.get("episodeCount", 0)
                } for season in seasons]
                item["episodeCatalogFile"] = str(episode_file)
        catalog["movies" if kind == "movie" else "series"] = enriched
    catalog["movieCount"] = len(catalog["movies"])
    catalog["seriesCount"] = len(catalog["series"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("TMDB catalogue:", catalog["movieCount"], "movies,", catalog["seriesCount"], "series")
if __name__ == "__main__":
    main()
