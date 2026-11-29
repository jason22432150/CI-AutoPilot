"""Per-user desktop lifetime lock, shared with future offline installers."""
from contextlib import contextmanager
from pathlib import Path
from agent_lock import file_lock, AgentBusy

class DesktopBusy(RuntimeError):
    pass

def desktop_lock_path(home=None):
    # Independent of installation location, application version and CWD.
    return (Path.home() if home is None else Path(home)) / ".ci-autopilot-desktop.lock"

@contextmanager
def desktop_lock(home=None):
    path = desktop_lock_path(home)
    # Do not delete the lock file on exit: another process may already have
    # opened that inode. The kernel releases the advisory lock on process exit.
    from contextlib import ExitStack
    with ExitStack() as stack:
        try:
            stack.enter_context(file_lock(path))
        except (AgentBusy, OSError) as exc:
            raise DesktopBusy("CI-AutoPilot 已在執行，或無法取得本機排他鎖") from exc
        yield
