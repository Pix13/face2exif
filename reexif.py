"""Re-EXIF: restore metadata to Facebook data dump media from HTML context."""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator

log = logging.getLogger("reexif")

CONSOLIDATED_DEFAULT = Path("/opt/backup-pix/consolidated")
OUT_DEFAULT = Path("/opt/backup-pix/exifed")
FB_PREFIX = "your_facebook_activity/"
MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".mp4", ".mov", ".webp"}


# --- french date parsing -------------------------------------------------

FR_MONTHS = {
    "janv": 1, "févr": 2, "mars": 3, "avr": 4, "mai": 5, "juin": 6,
    "juil": 7, "août": 8, "sept": 9, "oct": 10, "nov": 11, "déc": 12,
}

_FR_DATE_RE = re.compile(
    r"""^\s*
        ([A-Za-zéèêûôîïàâäç]+)\s+   # month word
        (\d{1,2}),\s*              # day
        (\d{4})\s+                 # year
        (\d{1,2}):(\d{2}):(\d{2})\s* # H:M:S
        (am|pm)\s*$""",
    re.VERBOSE | re.IGNORECASE,
)

def parse_french_date(text: str) -> datetime | None:
    if not text:
        return None
    m = _FR_DATE_RE.match(text)
    if not m:
        return None
    mon_word, day, year, hour, minute, sec, ampm = m.groups()
    mon_key = mon_word.lower()
    # accept both 3- and 4-char FB abbreviations; match longest-prefix
    month = None
    for key, num in FR_MONTHS.items():
        if mon_key == key or mon_key.startswith(key) or key.startswith(mon_key):
            if mon_key[:3] == key[:3]:
                month = num
                break
    if month is None:
        return None
    hour = int(hour) % 12
    if ampm.lower() == "pm":
        hour += 12
    return datetime(int(year), month, int(day), hour, int(minute), int(sec))


# --- html parsing --------------------------------------------------------

@dataclass
class Record:
    media_path: Path
    date: datetime | None
    title: str = ""
    caption: str = ""
    sender: str = ""
    ip: str = ""
    source_html: Path | None = None


def parse_html(path: Path, root: Path) -> list[Record]:
    from bs4 import BeautifulSoup
    html = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")
    title_el = soup.find("title")
    title = title_el.get_text(strip=True) if title_el else ""

    records: list[Record] = []
    for section in soup.select("section._a6-g"):
        # media hrefs
        hrefs: list[str] = []
        for a in section.find_all("a", href=True):
            hrefs.append(a["href"])
        for img in section.find_all("img", src=True):
            hrefs.append(img["src"])

        media_paths: list[Path] = []
        seen: set[Path] = set()
        for h in hrefs:
            mp = resolve_media_path(h, path, root)
            if mp and mp not in seen:
                seen.add(mp)
                media_paths.append(mp)
        if not media_paths:
            continue

        # "Date de création" table row
        date_creation: datetime | None = None
        ip = ""
        for td in section.select("td"):
            label_div = td.find("div", class_="_a6-q")
            if not label_div:
                continue
            label = label_div.get_text(strip=True)
            value_divs = td.find_all("div", class_="_a6-q")
            if len(value_divs) < 2:
                continue
            value = value_divs[1].get_text(strip=True)
            if label.lower().startswith("date de création"):
                date_creation = parse_french_date(value)
            elif label.lower().startswith("adresse ip"):
                ip = value

        # footer date
        footer_date: datetime | None = None
        footer = section.find("footer")
        if footer:
            fd = footer.find("div", class_="_a72d")
            if fd:
                footer_date = parse_french_date(fd.get_text(strip=True))

        date = date_creation or footer_date

        # sender (message pages)
        sender = ""
        h2 = section.find("h2", class_="_a6-i")
        if h2:
            sender = h2.get_text(strip=True)

        # caption — message body text. Strip sender h2 and footer first.
        caption = ""
        body_div = section.select_one("div._a6-p")
        if body_div:
            caption = " ".join(
                t.strip() for t in body_div.stripped_strings
                if t.strip() and "Date de création" not in t and "Adresse IP" not in t
            )
            # Drop the IP and date values from caption
            if ip:
                caption = caption.replace(ip, "").strip()
            if date_creation:
                # remove the raw date string if it leaked through
                pass

        for mp in media_paths:
            records.append(Record(
                media_path=mp,
                date=date,
                title=title,
                caption=caption,
                sender=sender,
                ip=ip,
                source_html=path,
            ))
    return records


def resolve_media_path(href: str, html_path: Path, root: Path) -> Path | None:
    if not href:
        return None
    if href.startswith(("data:", "http://", "https://", "mailto:", "#")):
        return None
    rel = href
    if rel.startswith(FB_PREFIX):
        rel = rel[len(FB_PREFIX):]
    # HTML uses <base href="../../../"> which resolves to root. Strip leading "./" or "/".
    rel = rel.lstrip("./").lstrip("/")
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    if candidate.is_file() and candidate.suffix.lower() in MEDIA_EXTS:
        return candidate
    return None


# --- manifest ------------------------------------------------------------

def build_manifest(root: Path) -> tuple[dict[Path, Record], list[tuple[Path, Path]]]:
    manifest: dict[Path, Record] = {}
    collisions: list[tuple[Path, Path]] = []
    for html in root.rglob("*.html"):
        try:
            records = parse_html(html, root)
        except Exception as e:
            log.warning("parse_html failed for %s: %s", html, e)
            continue
        for rec in records:
            if rec.media_path in manifest:
                collisions.append((rec.media_path, html))
                continue
            manifest[rec.media_path] = rec
    return manifest, collisions


def sweep_orphans(root: Path, manifest: dict[Path, Record]) -> list[Path]:
    orphans: list[Path] = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() not in MEDIA_EXTS:
            continue
        if p not in manifest:
            orphans.append(p)
    return orphans


# --- exiftool driver -----------------------------------------------------

class ExifToolBatch:
    """Drives a persistent `exiftool -stay_open True -@ -` process.

    Each write() enqueues tags for one file. flush() sends a -execute barrier
    and waits for {ready} so we know the write completed.
    """

    def __init__(self) -> None:
        self.proc = subprocess.Popen(
            ["exiftool", "-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self._pending = 0

    def write(self, media: Path, tags: dict[str, str]) -> None:
        assert self.proc.stdin is not None
        # Note: omit -q because it suppresses the {ready} sentinel in exiftool 13.44.
        lines = ["-overwrite_original", "-m"]
        for key, value in tags.items():
            lines.append(f"-{key}={value}")
        lines.append(str(media))
        lines.append("-execute")
        self.proc.stdin.write("\n".join(lines) + "\n")
        self.proc.stdin.flush()
        self._pending += 1
        self._drain_one()

    def _drain_one(self) -> None:
        assert self.proc.stdout is not None
        while True:
            line = self.proc.stdout.readline()
            if not line:
                return
            if line.strip() == "{ready}":
                self._pending -= 1
                return

    def flush(self) -> None:
        # _drain_one already blocks per write, so nothing buffered.
        return

    def close(self) -> None:
        if self.proc.stdin and not self.proc.stdin.closed:
            try:
                self.proc.stdin.write("-stay_open\nFalse\n")
                self.proc.stdin.flush()
            except BrokenPipeError:
                pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()


# --- apply pipeline ------------------------------------------------------

def dest_path(record: Record, out_root: Path) -> Path:
    name = record.media_path.name
    if record.date is None:
        return out_root / "unknown" / name
    d = record.date
    return out_root / f"{d.year:04d}" / f"{d.month:02d}" / f"{d.day:02d}" / name


def _tags_for_record(record: Record) -> dict[str, str]:
    tags: dict[str, str] = {}
    suffix = record.media_path.suffix.lower()
    is_video = suffix in {".mp4", ".mov"}
    if record.date is not None:
        stamp = record.date.strftime("%Y:%m:%d %H:%M:%S")
        if is_video:
            tags["QuickTime:CreateDate"] = stamp
            tags["QuickTime:ModifyDate"] = stamp
            tags["Keys:CreationDate"] = stamp
        else:
            tags["DateTimeOriginal"] = stamp
            tags["CreateDate"] = stamp
            tags["ModifyDate"] = stamp
            tags["XMP:DateCreated"] = stamp
    if record.title:
        if is_video:
            tags["Keys:Title"] = record.title
        else:
            tags["ImageDescription"] = record.title
            tags["XMP:Title"] = record.title
    comment_parts = []
    if record.caption:
        comment_parts.append(record.caption)
    if record.ip:
        comment_parts.append(f"source IP: {record.ip}")
    if comment_parts:
        comment = " | ".join(comment_parts)
        if is_video:
            tags["Keys:Description"] = comment
        else:
            tags["UserComment"] = comment
            tags["XMP:Description"] = comment
    if record.sender:
        if is_video:
            tags["Keys:Artist"] = record.sender
        else:
            tags["Artist"] = record.sender
    return tags


def apply_record(record: Record, out_root: Path, batch: ExifToolBatch) -> None:
    dst = dest_path(record, out_root)
    dst.parent.mkdir(parents=True, exist_ok=True)

    # Basename collision — append hash of source dir for uniqueness.
    if dst.exists() and not _same_file(dst, record.media_path):
        disambig = record.media_path.parent.name
        dst = dst.with_name(f"{dst.stem}__{disambig}{dst.suffix}")

    if not dst.exists():
        shutil.copy2(record.media_path, dst)

    tags = _tags_for_record(record)
    if tags:
        try:
            batch.write(dst, tags)
        except Exception as e:
            log.error("exiftool write failed for %s: %s", dst, e)

    if record.date is not None:
        ts = record.date.timestamp()
        os.utime(dst, (ts, ts))


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size
    except OSError:
        return False


# --- entry point ---------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-apply EXIF to Facebook data dump media.")
    parser.add_argument("--root", type=Path, default=CONSOLIDATED_DEFAULT,
                        help="Input consolidated dump root.")
    parser.add_argument("--out", type=Path, default=OUT_DEFAULT,
                        help="Output root (YYYY/MM/DD tree).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Scan and print manifest; do not copy or write tags.")
    parser.add_argument("--limit", type=int, default=0,
                        help="Process at most N media files (0 = no limit).")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    root: Path = args.root.resolve()
    out: Path = args.out.resolve()
    if not root.is_dir():
        log.error("input root does not exist: %s", root)
        return 2
    out.mkdir(parents=True, exist_ok=True)

    log.info("scanning HTML under %s", root)
    manifest, collisions = build_manifest(root)
    log.info("manifest: %d media referenced, %d collisions", len(manifest), len(collisions))

    orphans = sweep_orphans(root, manifest)
    log.info("orphans on disk: %d", len(orphans))

    # Compose iterator: manifest entries first, then orphans as dateless records.
    def iter_records() -> Iterator[Record]:
        for rec in manifest.values():
            yield rec
        for p in orphans:
            yield Record(media_path=p, date=None)

    manifest_log = out / "_manifest.jsonl"
    errors_log = out / "_errors.log"
    collisions_log = out / "_collisions.log"

    with collisions_log.open("w") as f:
        for mp, html in collisions:
            f.write(f"{mp}\t{html}\n")

    dated = undated = errors = copied = 0
    batch: ExifToolBatch | None = None
    if not args.dry_run:
        batch = ExifToolBatch()
    try:
        with manifest_log.open("w") as mf, errors_log.open("w") as ef:
            for i, rec in enumerate(iter_records()):
                if args.limit and i >= args.limit:
                    break
                mf.write(json.dumps({
                    "src": str(rec.media_path),
                    "date": rec.date.isoformat() if rec.date else None,
                    "title": rec.title,
                    "sender": rec.sender,
                    "ip": rec.ip,
                }) + "\n")
                if rec.date is None:
                    undated += 1
                else:
                    dated += 1
                if args.dry_run:
                    continue
                try:
                    apply_record(rec, out, batch)  # type: ignore[arg-type]
                    copied += 1
                except Exception as e:
                    errors += 1
                    ef.write(f"{rec.media_path}\t{e}\n")
                    log.warning("apply failed for %s: %s", rec.media_path, e)
    finally:
        if batch is not None:
            batch.close()

    print(f"scanned HTML files — see {manifest_log}")
    print(f"media referenced:      {len(manifest)}")
    print(f"  dated:               {dated}")
    print(f"  undated (orphans):   {undated}")
    print(f"collisions (dup ref):  {len(collisions)}")
    print(f"copied:                {copied}")
    print(f"errors:                {errors} (see {errors_log})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
