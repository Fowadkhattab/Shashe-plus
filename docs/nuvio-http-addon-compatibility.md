# Nuvio-compatible HTTP add-ons in Shashe Plus

Status: first live add-on enabled for a specifically identified Internet Archive item.

## Supported protocol

The client reads the Stremio/Nuvio HTTP add-on manifest and catalog resources:

- HTTPS `manifest.json`, `catalog/{type}/{catalogId}.json`, and `stream/{type}/{id}.json`.
- Catalog and stream JSON are fetched natively by WorkManager.
- The WebView displays the last cached catalog and refreshes its view when the background cache is populated.
- Remote JavaScript/plugin code is never downloaded or executed.
- Only direct HTTPS MP4 links on `archive.org` or its subdomains are currently accepted for playback.
- Metadata-only catalog entries remain visible but have no Watch action.

## Enabled source: Public Domain Archive

Manifest:
`https://raw.githubusercontent.com/Fowadkhattab/Shashe-plus/feature/nuvio-http-addon-compatibility/addons/public-domain-archive/manifest.json`

The first entry is **Night of the Living Dead (1968)**, directed by George A. Romero.

- Internet Archive item: `https://archive.org/details/night-of-the-living-dead-1968_202508`
- The item's metadata and page label its usage as **Public Domain Mark 1.0**.
- The metadata API lists an MP4 file named `Night of the Living Dead 1968.mp4`, size 596,645,320 bytes, duration 5,717 seconds, 640×480.
- Direct media URL: `https://archive.org/download/night-of-the-living-dead-1968_202508/Night%20of%20the%20Living%20Dead%201968.mp4`
- Rights reference: `https://creativecommons.org/publicdomain/mark/1.0/`

This is a user-uploaded Internet Archive item whose record carries a Public Domain Mark. The marker is the evidence available in the source record; it is not an independent legal opinion about every jurisdiction or every restoration/transfer. Keep the item-specific attribution and rights link visible in player credits.

## Refresh and playback safeguards

- Refresh runs when the app opens and every six hours through WorkManager.
- Failed add-ons are skipped silently and the last good cache is preserved.
- Direct stream links must use HTTPS, an allowlisted Archive.org host and an MP4 path.
- Redirects are disabled for JSON/API retrieval. The media player follows the media host's normal streaming redirects.
- No torrent, external browser hand-off, generic third-party host, or JavaScript plugin is enabled by this source.

## Not yet verified

- A full Android device playback session has not yet been completed.
- The 596 MB MP4 could not be downloaded/streamed by the web scraper because it exceeds its 50 MB processing limit; the Internet Archive metadata and item page do identify it as an MP4.
- Access and playback from Syria have not been tested.
- This is a one-film proof of a real catalog-to-stream path, not a large commercial movie library.

## Adding more titles

Add only individually reviewed items with a reliable rights record, a direct supported MP4 URL, and an item-specific license reference. A manifest being public does not by itself establish the rights to its catalog or streams.


## Additional item-level records (2027-01-01)

Two more feature films were added after checking their individual Internet Archive metadata records:

- **Nosferatu (1922)** — item `nosferatu-1922_202504`; metadata returns `Public Domain Mark 1.0`, MP4 `Nosferatu (1922).mp4`, 493,091,534 bytes, duration 4,751.96 seconds, 368×288. The underlying 1922 film is public domain in the United States; separately copyrighted restoration or score rights may differ.
- **Danger Lights (1930)** — item `DangerLightsreformatted`; metadata returns `Public Domain Mark 1.0`, MP4 `DangerLightsreformatted.mp4`, 730,391,656 bytes, duration 4,415.18 seconds, 720×540.

Each catalog item now carries its own `rightsVerified`, `rightsBasis`, and `licenseUrl`. The Android repository requires the item-level flag and a non-empty license URL before requesting its stream. The add-on-level registry approval alone is not sufficient. The Public Domain Mark is the Internet Archive record's label, not independent legal advice for every jurisdiction.

- **The General (1926)** — item `The_General_Buster_Keaton`; metadata declares the Creative Commons Public Domain mark and provides `The_General.mp4` (412,400,222 bytes, 4,723.85 seconds, 640×480) plus a smaller 512Kb MP4 derivative.
