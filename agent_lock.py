"""Cross-process advisory locks for local Agent sessions and workspaces."""
import hashlib
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path

class AgentBusy(RuntimeError):
    pass

def lock_keys(repo, branch, workspace, session):
    canonical = os.path.normcase(str(Path(workspace).resolve()))
    return sorted({
        "repository:" + repo.casefold() + ":" + branch,
        "workspace:" + canonical,
        "session:" + session.casefold(),
    })

@contextmanager
def file_lock(path):
    # Keep lock files: removing a locked file could create two distinct inodes
    # for the same logical lock. The OS releases locks when a process exits.
    with open(path, "a+b", buffering=0) as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise AgentBusy("Agent binding is busy or lock cannot be acquired") from None
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

@contextmanager
def agent_lock(directory, repo, branch, workspace, session):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ExitStack() as stack:
        for key in lock_keys(repo, branch, workspace, session):
            name = hashlib.sha256(key.encode("utf-8")).hexdigest() + ".lock"
            stack.enter_context(file_lock(directory / name))
        yield

def lock_directory(state_path):
    return Path(state_path).parent / ".ci-autopilot-agent-locks"
