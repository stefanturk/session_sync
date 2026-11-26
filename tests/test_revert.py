import pytest

from tests.conftest import als_marked, record


def test_edited_set_goes_back(alice, project):
    original = (project / "My Song.als").read_bytes()
    (project / "My Song.als").write_bytes(als_marked("fooling around"))
    assert alice.review().has_changes
    result = alice.revert()
    assert (project / "My Song.als").read_bytes() == original
    assert result.restored == ["My Song.als"]
    assert (result.trash / "My Song.als").read_bytes() == als_marked("fooling around")
    assert alice.status().state == "up_to_date"


def test_deleted_sample_comes_back(alice, project):
    (project / "Samples/Recorded/Vocal.wav").unlink()
    alice.revert()
    assert (project / "Samples/Recorded/Vocal.wav").read_bytes() == b"vocal audio"


def test_new_recording_kept_when_asked(alice, project):
    new = record(project, "Samples/Recorded/New.wav", b"new take")
    result = alice.revert(remove_new=False)
    assert new.exists() and result.removed == []


def test_new_recording_trashed(alice, project):
    new = record(project, "Samples/Recorded/New.wav", b"new take")
    result = alice.revert()
    assert not new.exists()
    assert (result.trash / "Samples/Recorded/New.wav").read_bytes() == b"new take"


def test_nothing_changed_is_a_noop(alice, project):
    result = alice.revert()
    assert result.trash is None and not result.restored and not result.removed


def test_missing_object_changes_nothing(alice, project, monkeypatch):
    (project / "Samples/Recorded/Vocal.wav").unlink()
    (project / "My Song.als").write_bytes(als_marked("x"))
    monkeypatch.setattr(alice.storage, "existing_objects", lambda shas: set())
    with pytest.raises(FileNotFoundError):
        alice.revert()
    assert (project / "My Song.als").read_bytes() == als_marked("x")


def test_version_unchanged(alice, project):
    before, remote = alice.base_version, alice.remote_version()
    (project / "My Song.als").write_bytes(als_marked("y"))
    alice.revert()
    assert (alice.base_version, alice.remote_version()) == (before, remote)
