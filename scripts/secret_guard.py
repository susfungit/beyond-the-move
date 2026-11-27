"""Install local Git hooks, or audit locally reachable history with Gitleaks 8."""

import fnmatch
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "gitleaks.toml"
MARKER = "# Beyond the Move credential guard"
PRIVATE_NAMES = (
    ".env",
    ".env.*",
    ".envrc",
    ".rhistory",
    ".python_history",
    ".bash_history",
    ".zsh_history",
    "*.log",
    "*.log.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "credentials.json",
    "application_default_credentials.json",
    "service-account*.json",
    "service_account*.json",
    "client_secret*.json",
    "id_rsa",
    "id_ed25519",
)
PRIVATE_DIRS = {"logs", "production", ".btm"}


class Blocked(Exception):
    pass


def git(*args, data=None):
    return subprocess.run(
        ["git", *args],
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
    ).stdout


def private_path(path):
    parts = os.fsdecode(path).lower().split("/")
    name = parts[-1]
    if PRIVATE_DIRS.intersection(parts[:-1]):
        return True
    return name != ".env.example" and any(
        fnmatch.fnmatchcase(name, p) for p in PRIVATE_NAMES
    )


def scan(stream, location):
    # Intentionally suppress all scanner output, even when its configuration is invalid.
    result = subprocess.run(
        [
            "gitleaks",
            "stdin",
            "--config",
            str(CONFIG),
            "--redact=100",
            "--no-banner",
            "--ignore-gitleaks-allow",
            "--gitleaks-ignore-path",
            os.devnull,
            "--max-decode-depth",
            "2",
            "--log-level",
            "error",
        ],
        input=stream,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if result.returncode == 1:
        raise Blocked(
            f"Possible credential in {location}. Inspect locally before retrying."
        )
    if result.returncode != 0:
        raise Blocked("The credential scanner could not complete.")


class Guard:
    def __init__(self):
        self.seen = set()
        self.empty = git("hash-object", "--stdin", data=b"").strip()

    def entry(self, oid, mode, path, location, historic=False):
        if private_path(path) and not (historic and oid == self.empty):
            raise Blocked(
                f"Private configuration, history or log path in {location}. "
                "Use git status or git show --stat locally to identify the file."
            )
        if mode == b"160000" or oid in self.seen:
            return
        self.seen.add(oid)
        scan(git("cat-file", "blob", oid), f"{location}, blob {oid[:12].decode()}")

    def staged(self):
        raw = git(
            "diff",
            "--cached",
            "--raw",
            "--no-abbrev",
            "--no-renames",
            "--diff-filter=AMT",
            "-z",
        ).split(b"\0")
        paths = []
        for header, path in zip(raw[::2], raw[1::2]):
            _, mode, _, oid, _ = header.split()
            paths.append(path)
            self.entry(oid, mode, path, "the Git index")
        if paths:
            scan(b"\n".join(paths), "staged filenames")

    def history(self, tips):
        commits = git("rev-list", *tips).splitlines() if tips else []
        paths = set()
        for commit in commits:
            location = "commit " + commit[:12].decode()
            scan(git("show", "-s", "--format=%B", commit), location + " message")
            for record in git("ls-tree", "-r", "-z", commit).split(b"\0"):
                if record:
                    header, path = record.split(b"\t", 1)
                    mode, _, oid = header.split()
                    paths.add(path)
                    self.entry(oid, mode, path, location, historic=True)
        if paths:
            scan(b"\n".join(sorted(paths)), "committed filenames")
        return len(commits)

    def tips(self, refs):
        tips = []
        for name, oid in refs:
            scan(name, "ref name")
            while git("cat-file", "-t", oid).strip() == b"tag":
                body = git("cat-file", "tag", oid)
                scan(body, "tag message")
                oid = body.splitlines()[0].split()[1]
            kind = git("cat-file", "-t", oid).strip()
            if kind == b"commit":
                tips.append(oid)
            elif kind == b"blob":
                scan(git("cat-file", "blob", oid), "tagged blob")
            else:
                raise Blocked("Unsupported ref type. Push stopped before transmission.")
        return self.history(tips)


def install():
    # Install in Git metadata so protection stays active when switching to older branches.
    custom = subprocess.run(
        ["git", "config", "--get", "core.hooksPath"], stdout=subprocess.DEVNULL
    )
    if custom.returncode == 0:
        raise Blocked(
            "This checkout has a custom hooks directory. Integrate the guard with the existing hooks."
        )
    hooks = Path(os.fsdecode(git("rev-parse", "--git-path", "hooks").strip())).resolve()
    hooks.mkdir(parents=True, exist_ok=True)
    actions = {"pre-commit": "staged", "commit-msg": "message", "pre-push": "push"}
    for name in actions:
        dest = hooks / name
        if dest.exists() and MARKER not in dest.read_text():
            raise Blocked(f"Existing {name} hook requires integration.")
    private = hooks / "btm-guard"
    private.mkdir(exist_ok=True)
    shutil.copyfile(__file__, private / "secret_guard.py")
    shutil.copyfile(CONFIG, private / CONFIG.name)
    for name, action in actions.items():
        dest = hooks / name
        dest.write_text(
            f'#!/bin/sh\n{MARKER}\nexec python3 "$(dirname "$0")/btm-guard/secret_guard.py" {action} "$@"\n'
        )
        dest.chmod(0o755)
    print("Installed pre-commit, commit-msg and pre-push credential checks.")


def main(args):
    if not shutil.which("gitleaks"):
        raise Blocked("Install Gitleaks 8.30+ before continuing.")
    action = args[0] if args else ""
    if action == "install":
        scan(b"scanner self-test", "scanner configuration")
        install()
        return
    guard = Guard()
    if action == "staged":
        guard.staged()
    elif action == "message":
        scan(Path(args[1]).read_bytes(), "the commit message")
    elif action == "push":
        refs = []
        for line in sys.stdin.buffer:
            _, oid, name, _ = line.split()
            if oid.strip(b"0"):
                if not re.fullmatch(rb"[0-9a-f]{40}|[0-9a-f]{64}", oid):
                    raise Blocked("Invalid outgoing object ID.")
                refs.append((name, oid))
        guard.tips(refs)
    elif action == "history":
        refs = [
            line.rsplit(b" ", 1)
            for line in git(
                "for-each-ref", "--format=%(refname) %(objectname)"
            ).splitlines()
        ]
        count = guard.tips(refs)
        print(
            f"Checked {count} reachable commits and {len(guard.seen)} distinct file blobs."
        )
    else:
        raise Blocked("Use install, staged, message, push or history.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (Blocked, OSError, subprocess.CalledProcessError, ValueError) as exc:
        # Only emit our own diagnostics; OS/Git exceptions can include sensitive arguments.
        print(
            (
                str(exc)
                if isinstance(exc, Blocked)
                else "Credential check could not complete."
            ),
            file=sys.stderr,
        )
        sys.exit(1)
