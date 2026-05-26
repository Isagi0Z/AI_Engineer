"""
runtime.db.engine
===================
Singleton SQLite engine manager — runtime database lifecycle + connection pool.
"""

from __future__ import annotations

import queue
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Generator, Optional
from uuid import uuid4

from runtime.db.models import RuntimeDatabaseHandle

_DEFAULT_BASE = Path(__file__).resolve().parents[2] / ".runtime_databases"
_POOL_SIZE = 5


class _ConnectionPool:
    def __init__(self, path: str, size: int = _POOL_SIZE) -> None:
        self._path = path
        self._queue: queue.Queue[sqlite3.Connection] = queue.Queue(maxsize=size)
        for _ in range(size):
            self._queue.put(self._new_connection())

    def _new_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = self._queue.get()
        try:
            yield conn
        finally:
            self._queue.put(conn)

    def close_all(self) -> None:
        while not self._queue.empty():
            try:
                conn = self._queue.get_nowait()
                conn.close()
            except queue.Empty:
                break


class SqliteEngineManager:
    """Process-wide manager for per-application SQLite databases."""

    _instance: Optional["SqliteEngineManager"] = None
    _lock = threading.Lock()

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self._base_dir = base_dir or _DEFAULT_BASE
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._handles: Dict[str, RuntimeDatabaseHandle] = {}
        self._pools: Dict[str, _ConnectionPool] = {}
        self._init_lock = threading.Lock()

    @classmethod
    def instance(cls, base_dir: Optional[Path] = None) -> "SqliteEngineManager":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls(base_dir)
        return cls._instance

    @classmethod
    def reset_singleton(cls) -> None:
        with cls._lock:
            if cls._instance is not None:
                cls._instance.close_all()
            cls._instance = None

    def create_database(
        self,
        database_id: Optional[str] = None,
        schema_version: str = "1.0.0",
    ) -> RuntimeDatabaseHandle:
        db_id = database_id or str(uuid4())
        path = self._base_dir / f"{db_id}.sqlite"
        with self._init_lock:
            if db_id not in self._handles:
                if not path.exists():
                    conn = sqlite3.connect(str(path), check_same_thread=False)
                    conn.execute("PRAGMA foreign_keys = ON;")
                    conn.commit()
                    conn.close()
                self._handles[db_id] = RuntimeDatabaseHandle(
                    database_id=db_id,
                    path=str(path),
                    schema_version=schema_version,
                )
                self._pools[db_id] = _ConnectionPool(str(path))
        return self._handles[db_id]

    def get_handle(self, database_id: str) -> RuntimeDatabaseHandle:
        if database_id not in self._handles:
            return self.create_database(database_id=database_id)
        return self._handles[database_id]

    def pool(self, database_id: str) -> _ConnectionPool:
        self.get_handle(database_id)
        return self._pools[database_id]

    @contextmanager
    def connect(self, database_id: str) -> Generator[sqlite3.Connection, None, None]:
        with self.pool(database_id).connection() as conn:
            yield conn

    def drop_database(self, database_id: str) -> None:
        pool = self._pools.pop(database_id, None)
        if pool:
            pool.close_all()
        handle = self._handles.pop(database_id, None)
        if handle is None:
            return
        path = Path(handle.path)
        if path.exists():
            path.unlink()

    def close_all(self) -> None:
        for pool in self._pools.values():
            pool.close_all()
        self._pools.clear()
        self._handles.clear()


def get_engine_manager() -> SqliteEngineManager:
    return SqliteEngineManager.instance()
