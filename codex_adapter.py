"""Explicitly opt-in, local Codex CLI continuation; never accesses ChatGPT web."""
import argparse
import os
import re
import shutil
import sys
import subprocess
import tempfile
from pathlib import Path
from dataclasses import dataclass
from autopilot import parse_status
from agent_process import run_cancellable, TurnCancelled
from console_output import safe_print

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

def find_codex():
    """Resolve a native executable, including common Finder PATH omissions."""
    candidate = shutil.which("codex")
    if not candidate and sys.platform == "darwin":
        candidate = next((p for p in ("/opt/homebrew/bin/codex", "/usr/local/bin/codex")
                          if os.path.isfile(p) and os.access(p, os.X_OK)), None)
    if not candidate:
        raise RuntimeError("找不到 Codex CLI；請安裝原生執行檔並登入")
    path = Path(candidate).resolve(strict=True)
    if path.suffix.lower() in {".cmd", ".bat", ".ps1"}:
        raise RuntimeError("請使用原生 Codex 執行檔，不使用 shell wrapper")
    return path

def probe_codex(executable):
    """Only check local CLI startup/version; never invoke a model or read credentials."""
    try:
        result = subprocess.run([str(executable), "--version"], capture_output=True,
                                encoding="utf-8", errors="replace", timeout=10,
                                check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                if os.name == "nt" else 0)
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("Codex 版本檢測失敗；請確認 CLI 安裝") from None
    if result.returncode:
        raise RuntimeError("Codex 版本檢測失敗；請確認 CLI 安裝")
    match = re.search(r"\b\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?\b", result.stdout[:4096])
    return match.group(0) if match else "版本未辨識"

def command(executable, session, output, workspace_write=False):
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", session):
        raise ValueError("請提供明確的 Codex Session UUID，不支援 --last 或 ChatGPT 網址")
    if Path(executable).suffix.lower() in {".cmd", ".bat", ".ps1"}:
        raise ValueError("請使用原生 Codex 執行檔，不使用 shell wrapper")
    sandbox = "workspace-write" if workspace_write else "read-only"
    return [str(executable), "--ask-for-approval", "never", "exec", "--sandbox", sandbox,
            "--output-last-message", str(output), "resume", session, "-"]

def run_turn(workspace, session, prompt, *, workspace_write=False, timeout=600,
             executable=None, cancel=None):
    workspace = Path(workspace).resolve(strict=True)
    if not workspace.is_dir() or not (workspace / ".git").exists():
        raise ValueError("工作目錄必須為明確指定的本機 Git 工作區")
    if not isinstance(timeout, int) or not 30 <= timeout <= 3600:
        raise ValueError("timeout 必須介於 30 至 3600 秒")
    if not prompt.strip() or len(prompt) > 2000:
        raise ValueError("續接訊息必須介於 1 至 2000 字元")
    try:
        executable = Path(executable).resolve(strict=True) if executable else find_codex()
    except (OSError, RuntimeError):
        return TurnResult("HUMAN_REQUIRED", "找不到可用的原生 Codex CLI；請確認安裝")
    with tempfile.TemporaryDirectory(prefix="ci-autopilot-codex-") as directory:
        output = Path(directory) / "final.txt"
        args = command(executable, session, output, workspace_write)
        # The GitHub monitoring token is not needed by the agent.
        env = {k: v for k, v in os.environ.items()
               if k.upper() not in {"GH_TOKEN", "GITHUB_TOKEN"}}
        try:
            result = run_cancellable(args, cwd=workspace, env=env,
                                     input=prompt.strip() + "\n" + MARKER_INSTRUCTION,
                                     timeout=timeout, cancel=cancel)
        except TurnCancelled:
            return TurnResult("HUMAN_REQUIRED", "已要求停止 Codex；請確認工作區及外部工具狀態")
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
        safe_print("Preview only; no agent invoked. Add --execute to authorize one turn.")
        return 0
    try:
        result = run_turn(args.workspace, args.session, args.message,
                          workspace_write=args.workspace_write, timeout=args.timeout)
    except (OSError, ValueError) as exc:
        safe_print(str(exc))
        result = TurnResult("HUMAN_REQUIRED")
    if result.message:
        # Prevent an unrecognized raw marker from being treated as the final status.
        safe_print(result.message.rstrip())
    safe_print(f"[AUTO:{result.status}]")
    return 0 if result.status in {"CONTINUE", "WAIT_CI", "COMPLETED"} else 2

if __name__ == "__main__":
    raise SystemExit(main())
