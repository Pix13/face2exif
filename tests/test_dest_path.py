from datetime import datetime
from pathlib import Path

from reexif import Record, dest_path


def test_dated_goes_to_yyyy_mm_dd(tmp_path):
    rec = Record(media_path=Path("/src/posts/media/A_1/photo.jpg"),
                 date=datetime(2014, 9, 13, 18, 0, 0))
    assert dest_path(rec, tmp_path) == tmp_path / "2014/09/13/photo.jpg"


def test_no_date_goes_to_unknown(tmp_path):
    rec = Record(media_path=Path("/src/posts/media/A_1/photo.jpg"), date=None)
    assert dest_path(rec, tmp_path) == tmp_path / "unknown/photo.jpg"


def test_zero_padding(tmp_path):
    rec = Record(media_path=Path("/src/x/y.jpg"), date=datetime(2014, 1, 5, 0, 0, 0))
    assert dest_path(rec, tmp_path) == tmp_path / "2014/01/05/y.jpg"
