import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
INDEX = DATA / "index"
MODEL = "text-embedding-3-large"
DIMENSIONS = 3072


def load_env():
    # Support both the repository root and the documented server/.env location.
    # Existing process variables win; root .env overrides file-level fallbacks.
    values = {}
    for path in (ROOT.parent / ".env", ROOT / "server" / ".env", ROOT / ".env"):
        if path.is_file():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    key, value = line.split("=", 1)
                    value = value.strip().strip('"').strip("'")
                    if value or key.strip() not in values:
                        values[key.strip()] = value
    for key, value in values.items():
        if not os.environ.get(key, "").strip():
            os.environ[key] = value


def required(key):
    load_env()
    value = os.environ.get(key, "").strip()
    if not value or value.lower() in {"your_key", "replace_me"}:
        raise RuntimeError(f"Missing {key}: set it in .env or the environment")
    return value


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(path)


def read_jsonl(path):
    with path.open(encoding="utf-8-sig") as f:
        return [json.loads(line) for line in f if line.strip()]

