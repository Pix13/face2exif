# Re-EXIF: Facebook Data Dump Metadata Restoration

**Date:** 2026-04-21
**Status:** Approved for planning

## Purpose

Facebook strips EXIF/metadata from media it serves in its data dumps. The surrounding HTML files, however, contain per-photo context — capture dates, album/thread titles, message bodies, and (for album photos) the source IP address. This tool parses those HTML files and writes the recovered context back into the media files' metadata, emitting a triaged copy of the dump organized by date.

## Inputs & Outputs

- **Input root:** `/opt/backup-pix/consolidated/` — Facebook data dump with:
  - `posts/album/*.html` + `posts/media/<Album>_<id>/*.{jpg,png,mp4,…}`
  - `messages/{inbox,filtered_threads,archived_threads,message_requests}/<thread>/message_1.html` with sibling `photos/`, `gifs/`, `videos/` dirs
  - `messages/photos/`, `messages/stickers_used/`, `live_videos/`, `saved_items_and_collections/`
- **Output root:** `/opt/backup-pix/exifed/` — rewritten copies organized as `YYYY/MM/DD/<basename>`. Files with no resolvable date go to `unknown/`.
- **Scale:** ~24,600 media files total (20.8k JPG, 1.7k PNG, 1.2k GIF, 815 MP4, 2 WEBP).
- **Preservation:** The source dump at `/opt/backup-pix/consolidated/` is never modified.

## Data Extraction Rules

### Album HTML (`posts/album/*.html`)
Each `<section class="_a6-g">` describes one photo:
- Media path: `<a href="your_facebook_activity/posts/media/.../xxx.jpg">` — the `your_facebook_activity/` prefix must be stripped before resolving against the consolidated root.
- **Canonical date:** `"Date de création"` label (e.g. `sep 13, 2014 6:00:00 pm`).
- IP: `"Adresse IP de la source"` label.
- Footer date (`<div class="_a72d">`): upload time — recorded as a secondary tag but not used for triage.
- Title: HTML `<title>` = album name.

### Message HTML (`messages/**/message_1.html`)
Each `<section class="_a6-g">` is one message:
- Media paths: any `href`/`src` to a real media file inside the section.
- **Canonical date:** the section's footer timestamp `<div class="_a72d">` (message send time).
- Sender: `<h2>` within the section.
- Caption: the section's message body text, if any.
- Title: HTML `<title>` = thread name.

### Other HTML (saved_items, live_videos, stickers_used)
Same `<section>` + footer date pattern as messages — no `"Date de création"`, so the footer date is canonical.

### Orphan media
Files on disk not referenced by any HTML → copied to `unknown/` with no EXIF date written and file mtime preserved.

### Path resolution
HTML `<base href>` is relative (`../../../`). All media hrefs in the dump begin with `your_facebook_activity/` which does not exist on disk in the consolidated tree — this prefix is stripped, then the remainder is resolved against the consolidated root.

### French date parsing
Month abbreviations as they appear in the dump: `janv, févr, mars, avr, mai, juin, juil, août, sept, oct, nov, déc`. Format: `<mon> <DD>, <YYYY> <H>:MM:SS (am|pm)`. All dates treated as naïve local time; no timezone conversion is applied (the dump is locale-formatted without tz info).

## Tags Written

Via `exiftool` (single authoritative tool for all formats):

| Format | Date fields | Other |
|---|---|---|
| JPEG/PNG (EXIF + XMP) | `DateTimeOriginal`, `CreateDate`, `ModifyDate`, `XMP:DateCreated` | `ImageDescription`=title, `XMP:Title`=title, `UserComment`=caption+IP, `Artist`=sender (messages) |
| MP4/MOV | `QuickTime:CreateDate`, `QuickTime:ModifyDate`, `Keys:CreationDate` | `Keys:Description`=caption, `Keys:Title`=title |
| GIF | `XMP:DateCreated` (exiftool writes XMP sidecar-free into GIF) | `XMP:Title`, `XMP:Description` |
| WEBP | `XMP:DateCreated`, `XMP:Title`, `XMP:Description` | — |

Filesystem `mtime` and `atime` on the output file are also set to the canonical date.

## Architecture

Single Python script `reexif.py`. Sections:

- `parse_french_date(text) -> datetime | None`
- `parse_html(path) -> list[Section]` — BeautifulSoup; returns records with `media_paths, date, title, caption, sender, ip, kind`
- `resolve_media_path(href, html_path) -> Path | None` — strip `your_facebook_activity/`, resolve against consolidated root, verify file exists
- `build_manifest(root) -> dict[Path, Record]` — walks all `*.html`, merges, first-seen wins on collision (logged)
- `sweep_orphans(root, manifest) -> list[Path]` — find-on-disk minus manifest
- `ExifToolBatch` — wraps `exiftool -stay_open True -@ argfile` for throughput (avoids one subprocess per file)
- `apply(record, out_root, batch)` — compute dest path, copy, enqueue exiftool args, chmod mtime/atime
- `main()` — argparse: `--root`, `--out`, `--dry-run`, `--limit N`, `--verbose`

Flow:
```
scan HTML → manifest → (+ orphans) → for each entry: copy to YYYY/MM/DD/ → exiftool write → set mtime
                                                                                    ↓
                                                                          (batched via stay_open)
```

## Error Handling & Edge Cases

- **Missing media on disk** (HTML references a file that isn't there): log and skip.
- **Unparseable dates:** file goes to `unknown/`, no EXIF date written, orphan counted separately from genuine orphans.
- **Basename collisions across source dirs** (same `12345.jpg` in two albums/threads): append parent dir id as suffix — `12345__<parent_dir_name>.jpg`. Detected on dest-path collision, not pre-scanned.
- **Duplicate HTML references to the same media** (cross-posted between album and a message): first-seen wins; log collisions to `/opt/backup-pix/exifed/_collisions.log`.
- **`exiftool` write errors:** per-file, log and continue; don't abort the batch.
- **Partial run resumption:** if a dest file already exists with correct mtime, skip (enables re-run without full re-copy).

## Observability

Final report printed to stdout:
```
HTML files scanned:      N
Media referenced:        N
  with canonical date:   N
  without date:          N
Orphan media on disk:    N
Collisions (dup ref):    N
Copied to YYYY/MM/DD:    N
Copied to unknown/:      N
exiftool errors:         N (see _errors.log)
Elapsed:                 Ns
```

Also written: `_manifest.jsonl`, `_errors.log`, `_collisions.log` inside output root.

## Testing

- Unit tests for `parse_french_date` covering every French month abbreviation, am/pm, edge cases (midnight, noon).
- Unit test for `resolve_media_path` with the `your_facebook_activity/` prefix and base href.
- Unit test for `parse_html` on representative fixtures: one album page, one message page with an embedded photo, one message page text-only.
- Integration: run against a 10-file subset (`--limit 10`) and inspect resulting `exiftool` output + destination tree.

## Non-Goals (v1)

- IP geolocation. The source IP is stored verbatim in `UserComment`; we do not resolve to GPS coordinates (unreliable).
- Timezone inference. Dates are written as naïve local time; no UTC conversion.
- Recovering faces, reactions, comments, or any other HTML content beyond dates/titles/captions/IPs.
- Modifying the source dump in any way.
- Concurrency. Single-threaded; `exiftool -stay_open` is the throughput lever.

## Dependencies

- System: `exiftool 13.44` (present at `/usr/bin/exiftool`).
- Python ≥ 3.11: `beautifulsoup4`, `lxml` (fast parser). No `piexif`/`PIL` needed — exiftool handles all writes.
