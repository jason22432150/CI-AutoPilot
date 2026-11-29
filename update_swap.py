"""Internal offline swap primitive; NOT a user-facing installer.

Caller must supply an authenticated, safely extracted staging tree and hold
exclusive process/installation exclusion for the entire call. The helper
does not establish either prerequisite and must not be called by a live app.
"""
import json
import os
import tempfile
from pathlib import Path
from agent_lock import file_lock

class RecoveryRequired(RuntimeError):
    def __init__(self, work):
        self.work = Path(work)
        super().__init__("Update interrupted; inspect preserved application trees in " + str(work))

def record(work, phase, live, stage):
    temp = work / "state.tmp"
    with temp.open("w", encoding="utf-8") as file:
        json.dump(dict(phase=phase, live=live.name, stage=stage.name,
                       previous="previous", failed="failed"), file)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temp, work / "state.json")

def real_directory(path):
    return path.is_dir() and not path.is_symlink() and not (
        hasattr(path, "is_junction") and path.is_junction())

def replace_offline(live, stage, check, *, assert_exclusive, rename=os.rename):
    """Switch sibling trees, retain old tree; restore on ordinary failures.

    check(path) must raise if a trusted staged/new build fails health checks.
    assert_exclusive() is the caller's independently established lifetime
    process-exclusion guard, not merely a check of whether this helper is busy.
    Power loss or OS-level rename failure may require manual recovery.
    """
    live, stage = Path(live).absolute(), Path(stage).absolute()
    if (live.name not in {"CI-AutoPilot", "CI-AutoPilot.app"}
            or not stage.name.startswith(".ci-autopilot-stage-")
            or live.parent != stage.parent or live == stage
            or not real_directory(live) or not real_directory(stage)):
        raise ValueError("Expected distinct standard application and private sibling staging directory")
    parent = live.parent.resolve(strict=True)
    live, stage = parent / live.name, parent / stage.name
    if live.stat().st_dev != stage.stat().st_dev or live.stat().st_dev != parent.stat().st_dev:
        raise ValueError("Application and stage must use the same filesystem")
    with file_lock(parent / ".ci-autopilot-update.lock"):
        assert_exclusive()
        check(stage)
        assert_exclusive()
        work = Path(tempfile.mkdtemp(prefix=".ci-autopilot-swap-", dir=parent))
        old, failed = work / "previous", work / "failed"
        record(work, "prepared", live, stage)
        try:
            rename(live, old)
            record(work, "old_saved", live, stage)
            rename(stage, live)
            record(work, "new_placed", live, stage)
            check(live)
            record(work, "verified", live, stage)
        except BaseException:
            # Never remove a tree or overwrite an unexpected destination.
            # If we cannot restore, leave all surviving trees and the journal.
            try:
                if old.exists():
                    if live.exists() or live.is_symlink():
                        if stage.exists() or stage.is_symlink():
                            raise RuntimeError("Unexpected live directory during rollback")
                        rename(live, failed)
                    rename(old, live)
                elif not live.exists():
                    raise RuntimeError("Neither previous nor live application found")
                record(work, "rolled_back", live, stage)
            except BaseException as exc:
                raise RecoveryRequired(work) from exc
            raise
        return work
