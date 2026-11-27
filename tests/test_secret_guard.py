import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import traceback
from urllib.error import HTTPError

import pytest
from beyond_the_move.providers import cloud

GUARD = Path(__file__).resolve().parents[1] / "scripts" / "secret_guard.py"


@pytest.fixture
def repo(tmp_path):
    if not shutil.which("gitleaks"):
        pytest.skip("Install Gitleaks to exercise Git hooks")
    work = tmp_path / "work"
    work.mkdir()

    def git(*args, ok=True):
        result = subprocess.run(["git", *args], cwd=work, capture_output=True)
        if ok:
            assert result.returncode == 0, result.stderr
        return result

    git("init", "-b", "main")
    git("config", "user.name", "Guard test")
    git("config", "user.email", "guard@example.invalid")
    subprocess.run([sys.executable, str(GUARD), "install"], cwd=work, check=True)
    return work, git


def synthetic():
    # Construct only in the temporary repository.
    return "AI" + "za" + hashlib.sha256(b"hook integration fixture").hexdigest()[:35]


def test_hook_checks_index_and_private_filenames(repo):
    work, git = repo
    (work / ".env.example").write_text("GEMINI_API_KEY=\nGOOGLE_APPLICATION_CREDENTIALS=\n")
    git("add", ".env.example")
    git("commit", "-m", "blank example")
    key = synthetic()
    f = work / "notes.txt"
    f.write_text(key + "\n")
    git("add", "notes.txt")
    f.write_text("clean worktree\n")
    blocked = git("commit", "-m", "notes", ok=False)
    assert blocked.returncode and key.encode() not in blocked.stderr + blocked.stdout
    git("add", "notes.txt")
    git("commit", "-m", "notes")
    f = work / "debug.log.1"
    f.write_text("ordinary log text\n")
    git("add", "-f", "debug.log.1")
    assert git("commit", "-m", "log", ok=False).returncode


def test_messages_and_intermediate_commits_blocked_before_push(repo, tmp_path):
    work, git = repo
    (work / "readme").write_text("clean")
    git("add", "readme")
    denied = git("commit", "-m", synthetic(), ok=False)
    assert denied.returncode and synthetic().encode() not in denied.stderr
    git("commit", "-m", "clean")
    remote = tmp_path / "remote.git"
    git("init", "--bare", str(remote))
    git("push", str(remote), "main")
    (work / "readme").write_text(
        "Authorization: Bearer " + hashlib.sha256(b"x").hexdigest()
    )
    git("add", "readme")
    git("-c", "core.hooksPath=/dev/null", "commit", "-m", "simulate unguarded clone")
    (work / "readme").write_text("clean again")
    git("commit", "-am", "remove test value")
    assert git("push", str(remote), "main", ok=False).returncode
    assert (
        git("rev-parse", "main~2").stdout.strip()
        in git("ls-remote", str(remote), "main").stdout
    )


def test_http_failure_omits_remote_body_url_and_reason(monkeypatch):
    key = synthetic()

    def fail(*args, **kwargs):
        raise HTTPError(
            "https://example.invalid/" + key, 403, key, {}, io.BytesIO(key.encode())
        )

    monkeypatch.setattr(cloud.urllib.request, "urlopen", fail)
    with pytest.raises(RuntimeError, match="Provider HTTP 403") as raised:
        cloud.post("https://example.invalid", {}, {"Authorization": key})
    assert key not in "".join(
        traceback.format_exception(raised.type, raised.value, raised.tb)
    )
