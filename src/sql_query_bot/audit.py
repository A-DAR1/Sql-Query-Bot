from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from .db.postgres import PostgresClient


class AuditLogger(Protocol):
    def log(self, record: dict[str, Any]) -> None: ...


class JsonlAuditLogger:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def log(self, record: dict[str, Any]) -> None:
        payload = {"recorded_at": datetime.now(timezone.utc).isoformat(), **record}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, default=str, ensure_ascii=False) + "\n")


class PostgresAuditLogger:
    def __init__(self, db: PostgresClient):
        self.db = db

    def log(self, record: dict[str, Any]) -> None:
        self.db.write_audit(record)


class CompositeAuditLogger:
    def __init__(self, loggers: list[AuditLogger]):
        self.loggers = loggers

    def log(self, record: dict[str, Any]) -> None:
        # A logging outage should not make a successful analytics query fail.
        for logger in self.loggers:
            try:
                logger.log(record)
            except Exception:
                continue
