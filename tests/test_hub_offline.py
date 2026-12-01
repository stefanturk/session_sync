"""A shared folder Drive cannot read (timing out, signed out) must not stop the app starting."""

from pathlib import Path

from sessionsync.core import drivelink
from sessionsync.core.hub import Hub
from sessionsync.storage.master_folder import MasterFolderStorage


def _timeout_on(monkeypatch, name):
    real = Path.exists

    def exists(self, *a, **k):
        if self.name == name:
            raise TimeoutError(60, "Operation timed out")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "exists", exists)


def test_hub_with_unreadable_repo_json_lists_nothing(tmp_path, monkeypatch):
    (tmp_path / "Song" / ".sessionsync").mkdir(parents=True)
    (tmp_path / "Song" / ".sessionsync" / "repo.json").write_text("{}")
    _timeout_on(monkeypatch, "repo.json")
    assert Hub(tmp_path).songs() == []
    assert MasterFolderStorage.song_around(tmp_path / "Song") is None
    assert drivelink.find_shared_folders([tmp_path]) == []
