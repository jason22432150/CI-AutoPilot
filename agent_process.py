"""Cancellable subprocess execution; no shell, no automatic replay."""
import os
import signal
import subprocess
import time

class TurnCancelled(Exception):
    pass

def stop_process(process):
    # POSIX: signal the isolated process group. Windows: attempt to stop the
    # process tree with taskkill, falling back to direct child termination.
    if os.name == "nt":
        if process.poll() is None:
            try:
                subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=5, check=False,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except (OSError, subprocess.SubprocessError):
                pass
        if process.poll() is None:
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        # Also signal surviving group members if the leader already exited.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=5)

def run_cancellable(args, *, cwd, env, input, timeout, cancel=None):
    if cancel is not None and cancel.is_set():
        raise TurnCancelled()
    flags = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
             | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) if os.name == "nt" else 0
    deadline = time.monotonic() + timeout
    process = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.PIPE,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               encoding="utf-8", start_new_session=os.name != "nt",
                               creationflags=flags)
    try:
        pending = input
        while True:
            if cancel is not None and cancel.is_set():
                raise TurnCancelled()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(args, timeout)
            try:
                process.communicate(input=pending, timeout=min(0.25, remaining))
                if cancel is not None and cancel.is_set():
                    raise TurnCancelled()
                return subprocess.CompletedProcess(args, process.returncode)
            except subprocess.TimeoutExpired:
                # communicate retains its original input after a timeout.
                pending = None
    except BaseException:
        stop_process(process)
        raise
