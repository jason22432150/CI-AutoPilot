"""Isolated updater handoff with explicit GUI confirmation."""
import json
import os
import shutil
import sys
import tempfile
import subprocess
import time
from pathlib import Path

from autopilot import GitHub, get_token
from desktop_lock import DesktopBusy
from update_install import install_candidate, health_check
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

def wait_for_parent(pid, timeout=60):
    """Wait for the original process to exit, not merely its GUI to close."""
    if type(pid) is not int or pid <= 0 or pid == os.getpid():
        raise ValueError("Invalid original process")
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x00100000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return
            raise OSError("Cannot verify original process exit")
        try:
            if kernel.WaitForSingleObject(handle, int(timeout * 1000)) != 0:
                raise TimeoutError("Original process did not exit")
        finally:
            kernel.CloseHandle(handle)
        return
    deadline = time.monotonic() + timeout
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        if time.monotonic() >= deadline:
            raise TimeoutError("Original process did not exit")
        time.sleep(0.25)

def spawn_app(exe, args, cwd):
    """Launch a separate bundle with its own native runtime environment."""
    env = dict(os.environ)
    for key in tuple(env):
        if key.startswith("_PYI_"):
            env.pop(key)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if sys.platform.startswith("linux"):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
    command = [str(exe), *args]
    kwargs = dict(cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.name == "nt":
        # Frozen Windows sets a DLL search directory in the parent. Clear it
        # while launching another bundle, then restore the original directory.
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        if not kernel.SetDllDirectoryW(None):
            raise OSError("Cannot reset DLL search directory")
        try:
            return subprocess.Popen(command, **kwargs)
        finally:
            kernel.SetDllDirectoryW(str(sys._MEIPASS) if getattr(sys, "frozen", False) else None)
    return subprocess.Popen(command, start_new_session=True, **kwargs)

def launch_helper(exe, plan):
    """Start copied app without shell or credentials on the command line."""
    return spawn_app(exe, ["--run-offline-update", str(plan), str(os.getpid())],
                     Path(plan).parent)

def successful_install(plan):
    """Revalidate plan/result binding; never infer success from a file alone."""
    helper = installed_app()
    if helper is None:
        raise ValueError("Missing independent updater")
    root, data, live, _ = read_plan(plan, helper, read_build_info())
    path = root / "result.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16384:
        raise ValueError("Missing valid update result")
    with path.open(encoding="utf-8") as handle:
        result = json.load(handle)
    if (not isinstance(result, dict) or result.get("status") != "verified"
            or result.get("old_commit") != data["old_commit"]
            or result.get("new_commit") != data["new_commit"]):
        raise ValueError("Update result not verified")
    return live, data

def restart_verified(plan):
    """Explicit user action after a successful update; no monitoring resume."""
    live, data = successful_install(plan)
    target = data["target"]
    health_check(live, target, data["new_commit"])
    exe = executable_path(live, target)
    return spawn_app(exe, [], live.parent)

def run_helper(plan, parent_pid=None):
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
        if parent_pid is not None:
            wait_for_parent(parent_pid)
        work = install_candidate(GitHub(get_token()), artifact, live, info, data["new_commit"])
        result.update(status="verified", recovery_directory=str(work))
        code = 0
    except TimeoutError:
        result["status"] = "timeout"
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
