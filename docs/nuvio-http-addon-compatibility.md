# Nuvio-compatible HTTP add-ons in Shashe Plus

Status: compatibility layer implemented; no third-party add-ons are enabled by default.

## Supported protocol subset

Shashe Plus reads the Stremio/Nuvio HTTP add-on manifest format:

- HTTPS `manifest.json` endpoints only.
- Manifest identity, version, declared types, resources and catalog descriptors are validated.
- Catalog requests use `GET /catalog/{type}/{catalogId}.json`.
- Manifest query parameters are preserved on resource requests.
- Catalog records are normalized into Shashe Plus movie/series entries.
- Metadata-only records remain non-playable; they never enable the Watch action.
- Add-on failures are isolated and skipped without user-facing dialogs or notifications.

The client does not execute add-on JavaScript or plugin bundles. The native HTTP bridge rejects non-HTTPS URLs, private/local network targets, redirects, non-JSON responses and responses larger than 4 MiB.

## Deliberate limitations

This first stage is catalog-only. It does not call `meta`, `stream` or `subtitles` resources, and does not import stream URLs. A future playback adapter requires a separately reviewed provider, documented distribution rights, explicit host allowlisting and playback-format validation.

## Enabling a source

Add an entry to `catalog/nuvio-addons.json` only after review:

```json
{
  "manifestUrl": "https://provider.example/manifest.json",
  "approved": true,
  "rightsVerified": true,
  "catalogOnly": true
}
```

All three booleans are mandatory. The registry is intentionally empty until a specific provider is approved. A public manifest or a working endpoint is not proof of content rights.

## Refresh behavior

The catalog adapter runs when the app opens and every six hours, alongside the existing WorkManager cache refresh. It remains hidden from the app UI.
