from datetime import datetime
from pathlib import Path

import pytest

from reexif import parse_html


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def album_tree(tmp_path: Path) -> Path:
    root = tmp_path / "consolidated"
    (root / "posts/album").mkdir(parents=True)
    (root / "posts/media/Album_1").mkdir(parents=True)
    (root / "posts/media/Album_1/photo1.jpg").write_bytes(b"x")
    (root / "posts/media/Album_1/photo2.jpg").write_bytes(b"y")
    html = root / "posts/album/5.html"
    html.write_text((FIXTURES / "album_sample.html").read_text())
    return root


@pytest.fixture
def msg_tree(tmp_path: Path) -> Path:
    root = tmp_path / "consolidated"
    (root / "messages/inbox/thread_1/photos").mkdir(parents=True)
    (root / "messages/inbox/thread_1/photos/p.jpg").write_bytes(b"y")
    html = root / "messages/inbox/thread_1/message_1.html"
    html.write_text((FIXTURES / "message_sample.html").read_text())
    return root


def test_album_extracts_two_records(album_tree):
    html = album_tree / "posts/album/5.html"
    records = parse_html(html, album_tree)
    assert len(records) == 2


def test_album_uses_date_de_creation(album_tree):
    html = album_tree / "posts/album/5.html"
    records = parse_html(html, album_tree)
    assert records[0].date == datetime(2014, 9, 13, 18, 0, 0)
    assert records[1].date == datetime(2014, 9, 13, 18, 5, 0)


def test_album_captures_title_and_ip(album_tree):
    html = album_tree / "posts/album/5.html"
    records = parse_html(html, album_tree)
    assert records[0].title == "84 Ans de Papy!"
    assert records[0].ip == "93.31.246.37"
    assert records[1].ip == ""


def test_album_media_paths_resolve(album_tree):
    html = album_tree / "posts/album/5.html"
    records = parse_html(html, album_tree)
    assert records[0].media_path == album_tree / "posts/media/Album_1/photo1.jpg"
    assert records[1].media_path == album_tree / "posts/media/Album_1/photo2.jpg"


def test_message_uses_footer_date(msg_tree):
    html = msg_tree / "messages/inbox/thread_1/message_1.html"
    records = parse_html(html, msg_tree)
    assert len(records) == 1
    assert records[0].date == datetime(2019, 1, 14, 18, 19, 55)


def test_message_captures_sender_title_caption(msg_tree):
    html = msg_tree / "messages/inbox/thread_1/message_1.html"
    records = parse_html(html, msg_tree)
    r = records[0]
    assert r.sender == "Charlotte Evrard"
    assert r.title == "Aude, Brun et Charly"
    assert "Regarde ça" in r.caption
