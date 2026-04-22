# Re-EXIF Implementation Journal

## 2026-04-21 Task 0: scaffolding
- requirements.txt, reexif.py skeleton, tests pkg, JOURNAL started

## Task 1: parse_french_date — 15 tests passing

## Task 2: resolve_media_path — 6 tests passing

## Task 3: parse_html — 6 tests passing, album+message fixtures

## Task 4: build_manifest + sweep_orphans — 2 tests passing

## Task 5: dest_path — 3 tests passing

## Task 6: ExifToolBatch — 1 test passing

## Task 7: apply_record + _tags_for_record — 2 tests passing

## Task 8: main CLI — smoke test of 50 files green

## 2026-04-22 Task 9: full run complete
- 24,602 media referenced, 24,602 copied, 0 errors
- 24,588 dated (99.94%), 14 undated (→ unknown/)
- 0 orphans; 10,649 cross-HTML duplicate references (first-seen wins, logged)
- Output: /opt/backup-pix/exifed/ (8.0 GB), triaged YYYY/MM/DD from 2006–2026
- Incident: initial nohup run overlapped with second run, producing disambig twins for every file. Cleaned up via `find … -name '*__*' -delete` (24,598 identical duplicates removed, all verified to have non-suffix twins with same EXIF).
- Spot-checks confirm DateTimeOriginal + ImageDescription populated from album title / sender.
