"""Atomic local receipt ledger, shared across app instances."""
import json
import sqlite3
from urllib.parse import urlsplit

def binding(config):
    return json.dumps([
        config["repo"].lower(), config["branch"],
        sorted({int(i.strip()) for i in config["ids"].split(",")}),
        urlsplit(config["url"]).path.rstrip("/").rsplit("/", 1)[-1].lower()
    ], separators=(",", ":"))

def event_id(key):
    if key is None:
        raise ValueError("Missing completed CI event")
    return json.dumps(key, separators=(",", ":"))

class Ledger:
    def __init__(self, path):
        self.path = str(path)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute("""CREATE TABLE IF NOT EXISTS receipts (
                binding TEXT NOT NULL, event TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (binding, event))""")
            db.commit()
            return db
        except Exception:
            db.close()
            raise

    def contains(self, config, key):
        db = self.connect()
        try:
            return db.execute("SELECT 1 FROM receipts WHERE binding=? AND event=?",
                              (binding(config), event_id(key))).fetchone() is not None
        finally:
            db.close()

    def claim(self, config, key):
        db = self.connect()
        try:
            with db:
                result = db.execute("INSERT OR IGNORE INTO receipts(binding,event) VALUES (?,?)",
                                    (binding(config), event_id(key)))
                return result.rowcount == 1
        finally:
            db.close()
