"""Historical manual review records only. Never an authorization source."""
from contextlib import closing
import json
import sqlite3
from dataclasses import asdict
from ai_ci import CIExpectation, correlate, _sha
from ai_ci_diagnostic import ManualReview
from ai_ci_repair import _source_path

class ReviewHistory:
    SQL = """CREATE TABLE review_history (
        repository TEXT NOT NULL, run_id INTEGER NOT NULL, attempt INTEGER NOT NULL,
        evidence TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(repository,run_id,attempt))"""

    def __init__(self,path):
        self.path = str(path)

    def record(self,cfg,key,review):
        if type(review) is not ManualReview or review.candidate is not True:
            raise ValueError("not a review candidate")
        o = review.observation
        expected = CIExpectation.from_config(cfg,"manual-review",key[0],o.event)
        if (not correlate(expected,o) or (o.run_id,o.attempt,"failure") not in key[1]
                or review.category not in ("compile","test")
                or not 0 < len(review.paths) <= 5
                or not all(_source_path(p) for p in review.paths)
                or len(set(review.paths)) != len(review.paths)
                or tuple(p for p,b in review.blobs) != review.paths
                or not all(_sha(b) for p,b in review.blobs)
                or not 0 < len(review.steps) <= 20
                or any(type(j) is not int or j<=0 or type(n) is not int or n<=0 for j,n in review.steps)
                or len(set(review.steps)) != len(review.steps)):
            raise ValueError("invalid review evidence")
        evidence = json.dumps(dict(observation=asdict(o),category=review.category,
                                   blobs=review.blobs,steps=review.steps,key=key),
                              sort_keys=True,separators=(",",":"))
        with closing(sqlite3.connect(self.path,timeout=5)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                objects=db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
                if not objects:
                    db.execute(self.SQL)
                elif objects != [("table","review_history",self.SQL)]:
                    raise ValueError("foreign review history schema")
                if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError("invalid review history")
                return db.execute("INSERT OR IGNORE INTO review_history(repository,run_id,attempt,evidence) VALUES (?,?,?,?)",
                                  (o.repository.lower(),o.run_id,o.attempt,evidence)).rowcount == 1
