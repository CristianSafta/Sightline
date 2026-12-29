"""Exercise filesystem and SQLite recovery using only disposable local data."""

import multiprocessing
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sightline.app import create_app
from sightline.contracts import Analysis, Layout, Observation
from sightline.files import exclusive_home, stage_removal
from sightline.media import Movie
from sightline.storage import Missing, Store, uid

LAYOUT = Layout(head=(0, 0, 0.2, 0.2), corners=((0.3, 0), (1, 0), (1, 1), (0.3, 1)))


def client(home):
    return TestClient(
        create_app(home, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    )


def video(store):
    with store.uploading() as mid:
        path = store.path(mid)
        path.write_bytes(b"clip")
        path.with_suffix(".webp").write_bytes(b"preview")
        store.add_media(mid, Movie(320, 180, 1000, "fixture", 4))
        return mid


def test_deleted_attempt_cannot_reset_label_timing(tmp_path):
    store = Store(tmp_path)
    sid = store.create_study(video(store), "Review", LAYOUT)
    assert store.detail(sid)["first_enqueue_revision"] is None
    store.reference(sid, 0, [None, "off"])
    first = store.enqueue(sid, "gaze")
    data = store.detail(sid)
    assert data["first_enqueue_revision"] == data["runs"][0]["reference_revision_at_enqueue"] == 1
    assert data["runs"][0]["reference_complete_at_enqueue"] is False
    store.cancel(first)
    store.delete_run(first)
    store.reference(sid, 1, ["unknown", "off"])
    store = Store(tmp_path)
    store.enqueue(sid, "astra")
    data = store.detail(sid)
    assert data["runs"][0]["reference_complete_at_enqueue"] is True
    assert data["runs"][0]["reference_revision_at_enqueue"] == 2
    assert data["first_enqueue_revision"] == 1
    store.reference(sid, 2, ["A1", "off"])
    assert store.detail(sid)["runs"][0]["reference_revision_at_enqueue"] == 2


def test_old_database_does_not_claim_a_frozen_review(tmp_path):
    store = Store(tmp_path)
    mid = video(store)
    sid = store.create_study(mid, "Before migration", LAYOUT)
    store.reference(sid, 0, ["A1", "off"])
    store.cancel(store.enqueue(sid, "gaze"))
    with store.connection(write=True) as con:
        con.execute("ALTER TABLE studies DROP COLUMN first_enqueue_revision")
        con.execute("ALTER TABLE studies DROP COLUMN cue_review")
        con.execute("ALTER TABLE runs DROP COLUMN reference_revision_at_enqueue")
        con.execute("ALTER TABLE runs DROP COLUMN reference_complete_at_enqueue")
    store = Store(tmp_path)
    data = store.detail(sid)
    assert data["first_enqueue_revision"] == -1
    assert "cue_review" not in data
    assert data["runs"][0]["reference_revision_at_enqueue"] is None
    assert data["runs"][0]["reference_complete_at_enqueue"] is None
    store.enqueue(sid, "astra")
    fresh = store.create_study(mid, "New", LAYOUT)
    assert store.detail(fresh)["first_enqueue_revision"] is None
    assert Store(tmp_path).detail(sid)["first_enqueue_revision"] == -1


def test_second_server_cannot_interrupt_live_analysis(tmp_path):
    with client(tmp_path) as first:
        store = first.app.state.store
        sid = store.create_study(video(store), "Fixture", LAYOUT)
        rid = store.enqueue(sid, "astra")
        assert store.progress(rid, 20)
        with pytest.raises(RuntimeError, match="SIGHTLINE_HOME"), client(tmp_path):
            pytest.fail("A second server acquired the same data directory.")
        assert store.detail(sid)["runs"][0]["status"] == "running"
        with client(tmp_path / "separate") as other:
            assert other.get("/api/health").status_code == 200
    with client(tmp_path) as restarted:
        assert restarted.app.state.store.detail(sid)["runs"][0]["status"] == "failed"


def test_existing_library_survives_journal_migration(tmp_path):
    store = Store(tmp_path)
    mid = video(store)
    sid = store.create_study(mid, "Existing study", LAYOUT)
    with store.connection(write=True) as con:
        # Reproduce the previous schema in this disposable database.
        con.execute("DROP TABLE pending_files")
    reopened = Store(tmp_path)
    assert reopened.detail(sid)["title"] == "Existing study"
    assert reopened.path(mid).read_bytes() == b"clip"
    reopened.remove_study(sid)
    assert not reopened.path(mid).exists()


def _interrupt(home, mid):
    # Exit without a single finally block, as if the server process disappeared
    # while encoding one upload and deleting another study.
    with exclusive_home(home):
        store = Store(home)
        with store.uploading() as incoming:
            path = store.path(incoming)
            path.write_bytes(b"partial")
            path.with_suffix(".webp").write_bytes(b"partial preview")
            store.expire_uploads()
            assert path.exists()
            with store.connection(write=True) as con:
                con.execute("DELETE FROM studies WHERE media_id=?", (mid,))
                con.execute("DELETE FROM media WHERE id=?", (mid,))
                stage_removal(store.path(mid))
                os._exit(17)


def test_interrupted_import_and_rollback_preserve_unrelated_files(tmp_path):
    store = Store(tmp_path)
    mid = video(store)
    sid = store.create_study(mid, "Fixture", LAYOUT)
    existing = store.path(mid)
    unrelated = tmp_path / f"{uid()}.mp4"
    unrelated.write_bytes(b"leave alone")
    child = multiprocessing.get_context("spawn").Process(target=_interrupt, args=(tmp_path, mid))
    child.start()
    child.join(30)
    assert child.exitcode == 17
    assert not existing.exists()
    with client(tmp_path) as restarted:
        assert restarted.app.state.store.detail(sid)["media_id"] == mid
        assert unrelated.read_bytes() == b"leave alone"
        assert existing.read_bytes() == b"clip"
        assert existing.with_suffix(".webp").read_bytes() == b"preview"
        assert set(tmp_path.glob("*.mp4")) == {existing, unrelated}
        assert list(tmp_path.glob("*.webp")) == [existing.with_suffix(".webp")]
        assert not list(tmp_path.glob("*.removing"))


def test_locked_thumbnail_rolls_back_video_and_study(tmp_path, monkeypatch):
    with client(tmp_path) as c:
        store = c.app.state.store
        mid = video(store)
        sid = store.create_study(mid, "Fixture", LAYOUT)
        path = store.path(mid)
        thumbnail = path.with_suffix(".webp")
        with thumbnail.open("rb"), monkeypatch.context() as patch:
            if os.name != "nt":
                rename = Path.rename

                def locked(src, dest):
                    if src == thumbnail:
                        raise PermissionError
                    return rename(src, dest)

                patch.setattr(Path, "rename", locked)
            assert c.delete("/api/studies/" + sid).status_code == 409
        assert store.detail(sid)["media_id"] == mid
        assert path.read_bytes() == b"clip"
        assert thumbnail.read_bytes() == b"preview"
        assert c.delete("/api/studies/" + sid).status_code == 204
        assert not path.exists() and not thumbnail.exists()


def test_deferred_cleanup_survives_restart_and_expired_discard(tmp_path, monkeypatch):
    with client(tmp_path) as c:
        store = c.app.state.store
        mid = video(store)
        with store.connection(write=True) as con:
            con.execute("UPDATE media SET created=0 WHERE id=?", (mid,))
        unlink = Path.unlink

        def locked(path, **kwargs):
            if path.name.endswith(".webp.removing"):
                raise PermissionError
            unlink(path, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(Path, "unlink", locked)
            store.expire_uploads()
        assert c.delete("/api/uploads/" + mid).status_code == 204
        assert len(list(tmp_path.glob("*.removing"))) == 1
    store = Store(tmp_path)
    assert not list(tmp_path.glob("*.removing"))
    with pytest.raises(Missing):
        store.media(mid)


def test_cancel_between_analysis_and_commit_keeps_cleanup_warning(tmp_path):
    store = Store(tmp_path)
    sid = store.create_study(video(store), "Fixture", LAYOUT)
    rid = store.enqueue(sid, "astra")
    assert store.progress(rid, 99)
    warning = "Remote deletion unconfirmed."
    result = Analysis(
        model="fixture",
        version="test",
        observations=[
            Observation(start_ms=a, end_ms=b, zone="off", reason="test")
            for a, b in store.clip(sid).windows()
        ],
        metadata={"cleanup_warning": warning},
    )
    store.cancel(rid)
    store.finish(rid, 100, result=result)
    run = store.detail(sid)["runs"][0]
    assert run["status"] == "cancelled" and run["error"] == warning and run["result"] is None
