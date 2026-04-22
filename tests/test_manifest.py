from datetime import datetime
from pathlib import Path

import pytest

from reexif import build_manifest, sweep_orphans


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "consolidated"
    (root / "posts/album").mkdir(parents=True)
    (root / "posts/media/Album_1").mkdir(parents=True)
    (root / "posts/media/Album_1/photo1.jpg").write_bytes(b"x")
    (root / "posts/media/Album_1/photo2.jpg").write_bytes(b"y")
    (root / "posts/media/Album_1/orphan.jpg").write_bytes(b"z")
    (root / "posts/album/5.html").write_text((FIXTURES / "album_sample.html").read_text())
    return root


def test_build_manifest_collects_records(tree):
    manifest, collisions = build_manifest(tree)
    assert (tree / "posts/media/Album_1/photo1.jpg") in manifest
    assert (tree / "posts/media/Album_1/photo2.jpg") in manifest
    assert manifest[tree / "posts/media/Album_1/photo1.jpg"].date == datetime(2014, 9, 13, 18, 0, 0)
    assert collisions == []


def test_sweep_orphans_finds_unreferenced(tree):
    manifest, _ = build_manifest(tree)
    orphans = sweep_orphans(tree, manifest)
    assert (tree / "posts/media/Album_1/orphan.jpg") in orphans
    assert (tree / "posts/media/Album_1/photo1.jpg") not in orphans
