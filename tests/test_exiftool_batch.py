import shutil
import subprocess
from pathlib import Path

import pytest

from reexif import ExifToolBatch

pytestmark = pytest.mark.skipif(shutil.which("exiftool") is None, reason="exiftool required")

FIXTURE_JPG = Path("/opt/backup-pix/consolidated/messages/inbox/charlotteevrard_10153518753619596/photos/2141323906121044.jpg")


def test_writes_date_to_jpeg(tmp_path):
    if not FIXTURE_JPG.is_file():
        pytest.skip("source fixture jpeg missing")
    dst = tmp_path / "t.jpg"
    shutil.copy2(FIXTURE_JPG, dst)
    batch = ExifToolBatch()
    try:
        batch.write(dst, {
            "DateTimeOriginal": "2014:09:13 18:00:00",
            "CreateDate": "2014:09:13 18:00:00",
            "ImageDescription": "Test Album",
        })
        batch.flush()
    finally:
        batch.close()
    out = subprocess.run(["exiftool", "-DateTimeOriginal", "-ImageDescription", "-s", "-s", str(dst)],
                         capture_output=True, text=True, check=True).stdout
    assert "2014:09:13 18:00:00" in out
    assert "Test Album" in out
