from pathlib import Path

import pytest

from reexif import resolve_media_path


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "consolidated"
    (root / "posts/media/Album_1").mkdir(parents=True)
    (root / "posts/media/Album_1/photo.jpg").write_bytes(b"x")
    (root / "messages/inbox/thread_1/photos").mkdir(parents=True)
    (root / "messages/inbox/thread_1/photos/p.jpg").write_bytes(b"y")
    (root / "posts/album").mkdir(parents=True)
    (root / "posts/album/5.html").write_text("")
    (root / "messages/inbox/thread_1/message_1.html").write_text("")
    return root


def test_strips_your_facebook_activity_prefix(tree):
    html = tree / "posts/album/5.html"
    href = "your_facebook_activity/posts/media/Album_1/photo.jpg"
    assert resolve_media_path(href, html, tree) == tree / "posts/media/Album_1/photo.jpg"


def test_handles_message_nesting(tree):
    html = tree / "messages/inbox/thread_1/message_1.html"
    href = "your_facebook_activity/messages/inbox/thread_1/photos/p.jpg"
    assert resolve_media_path(href, html, tree) == tree / "messages/inbox/thread_1/photos/p.jpg"


def test_returns_none_for_missing_file(tree):
    html = tree / "posts/album/5.html"
    assert resolve_media_path("your_facebook_activity/posts/media/Album_1/ghost.jpg", html, tree) is None


def test_returns_none_for_data_uri(tree):
    html = tree / "posts/album/5.html"
    assert resolve_media_path("data:image/png;base64,AAAA", html, tree) is None


def test_returns_none_for_external_http(tree):
    html = tree / "posts/album/5.html"
    assert resolve_media_path("https://www.facebook.com/stuff", html, tree) is None


def test_accepts_href_without_prefix_if_on_disk(tree):
    html = tree / "posts/album/5.html"
    href = "posts/media/Album_1/photo.jpg"
    assert resolve_media_path(href, html, tree) == tree / "posts/media/Album_1/photo.jpg"
