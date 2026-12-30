#!/usr/bin/env python3
"""Build a deduplicated live-TV catalogue from public M3U playlists."""
import json, re, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "https://iptv-org.github.io/iptv/"
ARAB_COUNTRIES = ["sy","eg","sa","ae","lb","jo","iq","ps","qa","kw","bh","om","ye","ma","dz","tn","ly","sd","mr","so","dj","km"]
COUNTRIES = ARAB_COUNTRIES + ["tr","us","uk","de"]
OTHER_COUNTRIES = [code for code in COUNTRIES if code not in ARAB_COUNTRIES]

# Regional channels are deliberately collected first. The Android app keeps the
# first 5,000 entries for fast startup, so global lists must not crowd Syria and
# the Arabic-speaking countries out of the on-device catalogue.
SOURCES = [
    ("قنوات سوريا — IPTV-org", BASE + "countries/sy.m3u"),
    ("القنوات العربية — IPTV-org", BASE + "languages/ara.m3u"),
]
SOURCES += [(f"قنوات {code.upper()}", BASE + f"countries/{code}.m3u")
            for code in ARAB_COUNTRIES if code != "sy"]
SOURCES += [(f"قنوات {code.upper()}", BASE + f"countries/{code}.m3u")
            for code in OTHER_COUNTRIES]
SOURCES += [(name, BASE + f"categories/{slug}.m3u") for name, slug in [
    ("أخبار","news"),("رياضة","sports"),("أطفال","kids"),("وثائقي","documentary"),
    ("ترفيه","entertainment"),("موسيقى","music"),("أفلام","movies"),("مسلسلات","series")
]]
SOURCES += [
    ("قنوات عالمية مجانية", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"),
    ("قنوات TDT", "https://www.tdtchannels.com/lists/tv.m3u"),
    ("Nexonic — قائمة قنوات عامة", "https://nexonic-technologies.github.io/nexonic-iptv/playlists/verified.m3u"),
    ("IPTV-org — جميع دول العالم", BASE + "index.m3u"),
]
BLOCK = re.compile(r"kurd|كورد|كردي|rudaw|kurdsat|iran|persian|farsi|ایران|فارسی|\.ir\b|press ?tv|irib|ifilm|manoto|gem tv|payam", re.I)
ATTR = re.compile(r'''([\w-]+)=(?:"([^"]*)"|'([^']*)'|([^\s,]*))''')

def get(url):
    req = Request(url, headers={"User-Agent":"ShashePlus-Catalog/1.0","Accept":"audio/x-mpegurl, application/vnd.apple.mpegurl, text/plain, */*"})
    with urlopen(req, timeout=18) as response:
        if response.status != 200: raise RuntimeError(f"HTTP {response.status}")
        data=response.read(40*1024*1024+1)
        if len(data)>40*1024*1024: raise RuntimeError("playlist too large")
        return data.decode("utf-8-sig", errors="replace")

def parse(text, source):
    rows=[]; meta=None; extgrp=""
    for raw in text.splitlines():
        line=raw.strip()
        if line.upper().startswith("#EXTINF"):
            meta=line; extgrp=""
        elif line.upper().startswith("#EXTGRP:"):
            extgrp=line.split(":",1)[1].strip()
        elif not line or line.startswith("#"):
            continue
        elif meta:
            if line.startswith(("https://","http://")) and not BLOCK.search(meta+" "+line) and not re.search(r"/(?:movie|series)/|s\d{1,2}e\d{1,3}", meta+" "+line, re.I):
                attrs={k:(a or b or c or "") for k,a,b,c in ATTR.findall(meta)}
                name=attrs.get("tvg-name") or meta.split(",",1)[-1].strip() or "بث مباشر"
                group=attrs.get("group-title") or extgrp or source
                rows.append({"name":name[:180],"group":group[:120],"url":line,"logo":attrs.get("tvg-logo","")[:1000],"country":(attrs.get("tvg-country","") or (group if "Xtream" in source else ""))[:80],"language":attrs.get("tvg-language","")[:120],"tvgId":attrs.get("tvg-id","")[:180],"kind":"live","source":source})
            meta=None; extgrp=""
    return rows

MANUAL_VERIFIED = [
    {
        "name": "Syria TV",
        "group": "Syria",
        "url": "https://live.kwikmotion.com/syriatvlive/syriatv.smil/playlist_dvr.m3u8",
        "country": "SY",
        "language": "Arabic",
        "tvgId": "SyriaTV.sy",
        "kind": "live",
        "source": "official-broadcaster-stream",
        "sourceUrl": "https://www.syria.tv/"
    },
    {
        "name": "الإخبارية السورية",
        "group": "Syria",
        "url": "https://www.youtube.com/live/COJXl4UYr8k",
        "youtubeVideoId": "COJXl4UYr8k",
        "country": "SY",
        "language": "Arabic",
        "tvgId": "Alikhbariah.sy",
        "kind": "live",
        "source": "official-broadcaster-youtube-live",
        "sourceUrl": "https://alikhbariah.com/live/",
        "sourceName": "قناة الإخبارية السورية"
    }
]

def main():
    unique={item["url"]: item for item in MANUAL_VERIFIED}
    good=0; failed=[]
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs=[(name,url,pool.submit(get,url)) for name,url in SOURCES]
        # Consume results in configured source order so verified global playlists are retained first.
        for name,url,job in jobs:
            try:
                raw=job.result()
                if not raw.lstrip().upper().startswith("#EXTM3U"): raise ValueError("not M3U")
                items=parse(raw,name)
                if items: good+=1
                for item in items: unique.setdefault(item["url"],item)
            except Exception as exc:
                failed.append({"source":name,"error":str(exc)[:180]})
    items=list(unique.values())[:10000]
    out={"schemaVersion":1,"generatedAt":int(time.time()),"sourcesChecked":len(SOURCES),"sourcesOk":good,"count":len(items),"items":items,"failedSources":failed[:30]}
    path=Path("catalog/live-channels.json"); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(f"Generated {len(unique)} unique channels; {good}/{len(SOURCES)} sources available.")
    if not unique: raise SystemExit("No channels were collected; refusing to overwrite the previous catalogue.")

if __name__ == "__main__": main()
