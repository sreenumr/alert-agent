import json
import sqlite3
import threading
from datetime import datetime, timezone

class AuditLog:
    def __init__(self,db_path:str):
        self._conn = sqlite3.connect(db_path,check_same_thread=False)
        self._lock = threading.Lock()
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS audit_log (
                   id         INTEGER PRIMARY KEY AUTOINCREMENT,
                   run_id     TEXT NOT NULL,
                   step       TEXT NOT NULL,
                   details    TEXT,
                   actor      TEXT,
                   created_at TEXT NOT NULL
               )"""
        )
        self._conn.commit()

    def write(self,run_id:str,step:str,details=None,actor:str="agent") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit_log (run_id, step, details, actor, created_at) VALUES (?, ? , ? ,? ,?)",
                (run_id,step,json.dumps(details),actor, datetime.now(timezone.utc).isoformat()),
            )
            self._conn.commit()

    def events(self,run_id:str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT step, details, actor, created_at FROM audit_log WHERE run_id = ? ORDER BY id",
                (run_id,),
            ).fetchall()
        return [
            {"step": s, "details": json.loads(d) if d else None, "actor": a, "created_at": t}
            for s, d, a, t in rows
        ]