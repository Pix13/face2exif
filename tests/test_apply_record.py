import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from reexif import ExifToolBatch, Record, apply_record

pytestmark = pytest.mark.skipif(shutil.which("exiftool") is None, reason="exiftool required")

FIXTURE_JPG = Path("/opt/backup-pix/consolidated/messages/inbox/charlotteevrard_10153518753619596/photos/2141323906121044.jpg")


def test_apply_record_copies_and_writes(tmp_path):
    if not FIXTURE_JPG.is_file():
        pytest.skip("source fixture jpeg missing")
    src = tmp_path / "src.jpg"
    shutil.copy2(FIXTURE_JPG, src)
    out = tmp_path / "out"
    rec = Record(
        media_path=src,
        date=datetime(2014, 9, 13, 18, 0, 0),
        title="Test Album",
        caption="hello",
        ip="1.2.3.4",
    )
    batch = ExifToolBatch()
    try:
        apply_record(rec, out, batch)
    finally:
        batch.close()
    dest = out / "2014/09/13/src.jpg"
    assert dest.is_file()
    # mtime set to the date
    assert int(os.path.getmtime(dest)) == int(rec.date.timestamp())
    # EXIF actually written
    proc = subprocess.run(
        ["exiftool", "-DateTimeOriginal", "-ImageDescription", "-UserComment", "-s", "-s", str(dest)],
        capture_output=True, text=True, check=True,
    )
    out_text = proc.stdout
    assert "2014:09:13 18:00:00" in out_text
    assert "Test Album" in out_text
    assert "1.2.3.4" in out_text


def test_apply_record_orphan_goes_to_unknown(tmp_path):
    if not FIXTURE_JPG.is_file():
        pytest.skip("source fixture jpeg missing")
    src = tmp_path / "orphan.jpg"
    shutil.copy2(FIXTURE_JPG, src)
    out = tmp_path / "out"
    rec = Record(media_path=src, date=None)
    batch = ExifToolBatch()
    try:
        apply_record(rec, out, batch)
    finally:
        batch.close()
    assert (out / "unknown/orphan.jpg").is_file()
