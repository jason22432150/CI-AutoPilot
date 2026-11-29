"""Isolated updater handoff. No GUI action starts it in this revision."""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from autopilot import GitHub, get_token
from desktop_lock import DesktopBusy
from update_install import install_candidate
from update_prepare import copy_application, installed_app
from update_stage import executable_path
from update_swap import RecoveryRequired, real_directory
from version_info import SHA, current_target, read_build_info

PREFIX = "CI-AutoPilot-updater-"

def valid_commit(value):
    return isinstance(value, str) and bool(SHA.fullmatch(value))

def prepare_helper(source, artifact, parent, info, expected_commit):
    """Copy the current app; create a one-shot local plan, without launching."""
    target, old = info.get("target"), info.get("commit")
    if (target != current_target() or not valid_commit(old)
            or not valid_commit(expected_commit) or old == expected_commit):
        raise ValueError("Unknown or incompatible build identity")
    source = Path(source).resolve(strict=True)
    artifact = Path(artifact).resolve(strict=True)
    parent = Path(parent).resolve(strict=True)
    expected_name = "CI-AutoPilot.app" if target.startswith("macos-") else "CI-AutoPilot"
    if (source.name != expected_name or not real_directory(source)
            or not artifact.is_file() or not parent.is_dir()
            or parent.is_relative_to(source) or artifact.is_relative_to(source)):
        raise ValueError("Invalid helper source or destination")
    work = Path(tempfile.mkdtemp(prefix=PREFIX, dir=parent))
    try:
        copy_application(source, work / source.name, target)
        exe = executable_path(work / source.name, target)
        if not exe.is_file() or not exe.resolve(strict=True).is_relative_to(work):
            raise ValueError("Missing copied updater executable")
        plan = work / "plan.json"
        with plan.open("x", encoding="utf-8") as file:
            json.dump(dict(schema=1, live=str(source), artifact=str(artifact),
                           target=target, old_commit=old, new_commit=expected_commit), file)
        return exe, plan
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise

def read_plan(plan, helper, info):
    plan = Path(plan).absolute()
    helper = Path(helper).resolve(strict=True)
    root = helper.parent
    if (not root.name.startswith(PREFIX) or plan.is_symlink()
            or plan.resolve(strict=True) != root / "plan.json"
            or not plan.is_file() or plan.stat().st_size > 16384):
        raise ValueError("Invalid independent updater plan")
    with plan.open(encoding="utf-8") as file:
        data = json.load(file)
    if (not isinstance(data, dict)
            or set(data) != {"schema", "live", "artifact", "target", "old_commit", "new_commit"}
            or type(data["schema"]) is not int or data["schema"] != 1
            or data["target"] != current_target() or data["target"] != info.get("target")
            or data["old_commit"] != info.get("commit")
            or not valid_commit(data["old_commit"]) or not valid_commit(data["new_commit"])
            or data["old_commit"] == data["new_commit"]
            or not isinstance(data["live"], str) or not isinstance(data["artifact"], str)):
        raise ValueError("Invalid update identity")
    live = Path(data["live"]).absolute()
    artifact = Path(data["artifact"]).resolve(strict=True)
    if (not real_directory(live) or live.name != helper.name or not artifact.is_file()
            or live.resolve() == helper or helper.is_relative_to(live.resolve())
            or live.resolve().is_relative_to(root) or artifact.is_relative_to(live.resolve())):
        raise ValueError("Updater must run outside the installation directory")
    return root, data, live, artifact

def write_result(root, result):
    temp = root / "result.tmp"
    with temp.open("x", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temp, root / "result.json")

def run_helper(plan):
    """Run only from an explicitly prepared copy; never retry an old plan."""
    if not getattr(sys, "frozen", False):
        return 2
    try:
        helper = installed_app()
        if helper is None:
            return 2
        info = read_build_info()
        root, data, live, artifact = read_plan(plan, helper, info)
        # One-shot reservation survives a crash; do not replay automatically.
        if (root / "result.json").exists():
            return 2
        with (root / "started").open("x", encoding="ascii") as file:
            file.write("1\n")
    except Exception:
        return 2
    result = dict(status="failed", old_commit=data["old_commit"], new_commit=data["new_commit"])
    code = 1
    try:
        work = install_candidate(GitHub(get_token()), artifact, live, info, data["new_commit"])
        result.update(status="verified", recovery_directory=str(work))
        code = 0
    except DesktopBusy:
        result["status"] = "busy"
    except RecoveryRequired as exc:
        result.update(status="recovery_required", recovery_directory=str(exc.work))
    except Exception:
        # Never persist raw network exceptions, URLs, credentials or process output.
        result["status"] = "failed"
    try:
        write_result(root, result)
    except Exception:
        return 3
    return code
