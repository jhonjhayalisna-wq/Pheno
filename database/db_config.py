from __future__ import annotations

import os
from pathlib import Path


_PROJECT_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _load_env_file() -> None:
    try:
        lines = _PROJECT_ENV_FILE.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise RuntimeError(
            f"Could not read database configuration file "
            f"{_PROJECT_ENV_FILE}: {exc}"
        ) from exc

    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(
                f"Invalid database configuration on line {line_number}."
            )
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if value[:1] == value[-1:] and value.startswith(("'", '"')):
            value = value[1:-1]
        if key.startswith("PHENOCOATER_DB_"):
            os.environ.setdefault(key, value)


def load_db_config() -> dict[str, str | int]:
    _load_env_file()
    database = os.environ.get("PHENOCOATER_DB_NAME", "").strip()
    user = os.environ.get("PHENOCOATER_DB_USER", "").strip()
    if not database or not user:
        raise ValueError(
            "Set PHENOCOATER_DB_NAME and PHENOCOATER_DB_USER in the "
            "project .env file or environment."
        )

    raw_port = os.environ.get("PHENOCOATER_DB_PORT", "3306").strip()
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError("PHENOCOATER_DB_PORT must be an integer.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("PHENOCOATER_DB_PORT must be between 1 and 65535.")

    return {
        "host": os.environ.get("PHENOCOATER_DB_HOST", "127.0.0.1").strip(),
        "port": port,
        "user": user,
        "password": os.environ.get("PHENOCOATER_DB_PASSWORD", ""),
        "database": database,
        "connection_timeout": 2,
        "charset": "utf8mb4",
        "collation": "utf8mb4_unicode_ci",
    }