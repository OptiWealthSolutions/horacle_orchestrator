"""drift.py : un seul `git status`, suivi de l'amont lu par for-each-ref, cache invalidé par l'empreinte du dépôt."""

import subprocess

import pytest

from orchestrator import drift
from orchestrator.registry import Project


def _git(root, *a):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                   check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "a.py").write_text("x = 1\n")
    (root / "b.txt").write_text("b\n")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "init")
    drift._SLOW.clear()
    return root


def _proj(root):
    return Project(id="p", name="P", path=str(root), branch="main")


def test_status_lists_modified_renamed_and_untracked(repo):
    (repo / "a.py").write_text("x = 2\n")
    _git(repo, "mv", "b.txt", "c d.txt")
    (repo / "new file.py").write_text("y = 1\n")
    oid, head, dirty = drift._status(repo)
    assert head == "main" and len(oid) == 40
    assert sorted(dirty) == ["a.py", "c d.txt", "new file.py"]


def test_detached_head(repo):
    _git(repo, "checkout", "-q", "--detach")
    assert drift._status(repo)[1] == "(détachée)"


def test_track_parsing():
    assert drift._track("") == (0, 0)
    assert drift._track("ahead 2") == (2, 0)
    assert drift._track("ahead 1, behind 3") == (1, 3)
    assert drift._track("gone") is None


def test_behind_upstream_and_unmerged_branch(repo, tmp_path):
    clone = tmp_path / "c"
    subprocess.run(["git", "clone", "-q", str(repo), str(clone)], check=True, capture_output=True)
    (repo / "a.py").write_text("x = 3\n")
    _git(repo, "commit", "-qam", "amont")
    _git(clone, "fetch", "-q")
    _git(clone, "switch", "-q", "-c", "feature/y")
    (clone / "z.py").write_text("z = 1\n")
    _git(clone, "add", ".")
    _git(clone, "commit", "-qm", "travail")
    _git(clone, "switch", "-q", "main")
    d = drift.project(_proj(clone))
    assert (d["ahead"], d["behind"]) == (0, 1)
    assert any("retard" in i["msg"] for i in d["issues"])
    assert d["unmerged"][0]["branch"] == "feature/y" and d["unmerged"][0]["commits"] == 1


def test_slow_part_cached_until_repo_changes(repo, monkeypatch):
    d1 = drift.project(_proj(repo))
    calls = []
    real = drift._git
    monkeypatch.setattr(drift, "_git", lambda root, *a, **k: calls.append(a[0]) or real(root, *a, **k))
    d2 = drift.project(_proj(repo))
    assert calls == ["status", "for-each-ref"] and d2["head"] == d1["head"]
    (repo / "a.py").write_text("x = 9\n")
    _git(repo, "commit", "-qam", "deux")
    calls.clear()
    d3 = drift.project(_proj(repo))
    assert "log" in calls and d3["head"]["subject"] == "deux"


def test_code_changed_uses_dirty_server_files(repo):
    d = drift.project(_proj(repo))
    base = drift.code_changed_at(repo, d["_dirty_files"], d["_server_commit_at"])
    (repo / "a.py").write_text("x = 4\n")
    d = drift.project(_proj(repo))
    assert drift.code_changed_at(repo, d["_dirty_files"], d["_server_commit_at"]) >= base
    assert d["dirty_code"] == 1


def test_proc_started_cached(monkeypatch):
    drift._STARTED.clear()
    n = []
    monkeypatch.setattr(drift, "_ps_started", lambda pid: n.append(pid) or 1000.0)
    assert drift._proc_started(42) == 1000.0 and drift._proc_started(42) == 1000.0
    assert n == [42]
