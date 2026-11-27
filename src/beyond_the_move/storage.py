import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

import fcntl
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent
SCHEMA = json.loads((ROOT / "schemas/production-0.1.schema.json").read_text())
VALIDATORS = {
    "0.1": Draft202012Validator(SCHEMA),
    "0.2": Draft202012Validator(
        json.loads((ROOT / "schemas/production-0.2.schema.json").read_text())
    ),
}


def VALIDATE(value):
    VALIDATORS[value["schema_version"]].validate(value)


def digest(value):
    raw = (
        value
        if isinstance(value, bytes)
        else json.dumps(value, sort_keys=True).encode()
    )
    return hashlib.sha256(raw).hexdigest()


def file_hash(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(value if isinstance(value, bytes) else value.encode())
    os.replace(tmp.name, path)


def save(path, value):
    write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read(path):
    return json.loads(Path(path).read_text())


def artifact(kind, game_id, **data):
    result = dict(kind=kind, schema_version="0.1", game_id=game_id, **data)
    VALIDATE(result)
    return result


@contextmanager
def lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
