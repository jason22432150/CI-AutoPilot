"""Explicitly opt-in, local Codex CLI continuation; never accesses ChatGPT web."""
import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from dataclasses import dataclass
from autopilot import parse_status

MARKER_INSTRUCTION = """
Continue the existing task in this workspace. Respect the existing task scope and
permissions; do not bypass approvals or sandbox restrictions. End the final response
with exactly one status marker on its own last line:
[AUTO:CONTINUE] when more work can proceed without new CI;
[AUTO:WAIT_CI] when a new CI run must finish;
[AUTO:HUMAN_REQUIRED] when human action or approval is needed;
[AUTO:COMPLETED] when all specified tasks are complete;
[AUTO:CONTEXT_LIMIT] when context handoff is required;
[AUTO:BLOCKED] when unable to proceed.
"""

@dataclass(frozen=True)
class TurnResult:
    status: str
    message: str = ""

def command(executable, session, output, workspace_write=False):
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", session):
        raise ValueError("請提供明確的 Codex Session UUID，不支援 --last 或 ChatGPT 網址")
    if Path(executable).suffix.lower() in {".cmd", ".bat", ".ps1"}:
        raise ValueError("請使用原生 Codex 執行檔，不使用 shell wrapper")
    sandbox = "workspace-write" if workspace_write else "read-only"
    return [str(executable), "--ask-for-approval", "never", "exec", "--sandbox", sandbox,
            "--output-last-message", str(output), "resume", session, "-"]

def run_turn(workspace, session, prompt, *, workspace_write=False, timeout=600,
             executable=None):
    workspace = Path(workspace).resolve(strict=True)
    if not workspace.is_dir() or not (workspace / ".git").exists():
        raise ValueError("工作目錄必須為明確指定的本機 Git 工作區")
    if not isinstance(timeout, int) or not 30 <= timeout <= 3600:
        raise ValueError("timeout 必須介於 30 至 3600 秒")
    if not prompt.strip() or len(prompt) > 2000:
        raise ValueError("續接訊息必須介於 1 至 2000 字元")
    executable = executable or shutil.which("codex")
    if not executable:
        return TurnResult("HUMAN_REQUIRED", "找不到 Codex CLI；請先安裝並登入")
    executable = Path(executable).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="ci-autopilot-codex-") as directory:
        output = Path(directory) / "final.txt"
        args = command(executable, session, output, workspace_write)
        # The GitHub monitoring token is not needed by the agent.
        env = {k: v for k, v in os.environ.items()
               if k.upper() not in {"GH_TOKEN", "GITHUB_TOKEN"}}
        try:
            result = subprocess.run(args, cwd=workspace, env=env,
                                    input=prompt.strip() + "\n" + MARKER_INSTRUCTION,
                                    encoding="utf-8", stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=timeout, check=False,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                    if os.name == "nt" else 0)
        except subprocess.TimeoutExpired:
            return TurnResult("HUMAN_REQUIRED", "Codex 執行逾時；請確認工作區及工作階段後再操作")
        except OSError:
            return TurnResult("HUMAN_REQUIRED", "Codex 無法啟動；請確認安裝及執行權限")
        if result.returncode != 0:
            return TurnResult("HUMAN_REQUIRED", f"Codex 結束碼 {result.returncode}；請檢查 CLI 狀態")
        try:
            with output.open("rb") as handle:
                raw = handle.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                return TurnResult("HUMAN_REQUIRED", "回覆超過讀取上限")
            message = raw.decode("utf-8")
        except (OSError, UnicodeError):
            return TurnResult("HUMAN_REQUIRED", "無法取得完整最終回覆")
        status = parse_status(message)
        return TurnResult(status or "HUMAN_REQUIRED", message)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--message", default="繼續下一步")
    parser.add_argument("--workspace-write", action="store_true",
                        help="Allow Codex to edit within its workspace sandbox")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--execute", action="store_true",
                        help="Explicitly authorize one Codex turn; otherwise preview only")
    args = parser.parse_args()
    if not args.execute:
        print("Preview only; no agent invoked. Add --execute to authorize one turn.")
        return 0
    try:
        result = run_turn(args.workspace, args.session, args.message,
                          workspace_write=args.workspace_write, timeout=args.timeout)
    except (OSError, ValueError) as exc:
        print(str(exc))
        result = TurnResult("HUMAN_REQUIRED")
    if result.message:
        # Prevent an unrecognized raw marker from being treated as the final status.
        print(result.message.rstrip())
    print(f"[AUTO:{result.status}]")
    return 0 if result.status in {"CONTINUE", "WAIT_CI", "COMPLETED"} else 2

if __name__ == "__main__":
    raise SystemExit(main())
