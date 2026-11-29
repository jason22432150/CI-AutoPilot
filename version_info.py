"""Local build identity and conservative, read-only Alpha update checks."""
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

VERSION = "0.1.0-alpha"
REPO = "jason22432150/CI-AutoPilot"
PREFIX = "/repos/" + REPO
TARGETS = {"macos-arm64", "macos-x64", "windows-x64", "linux-x64", "linux-arm64"}
SHA = re.compile(r"[0-9a-f]{40}")
BUILD_FILE = "ci-autopilot-build.json"

def current_target():
    system = {"darwin": "macos", "win32": "windows", "linux": "linux"}.get(sys.platform)
    machine = {"arm64": "arm64", "aarch64": "arm64", "amd64": "x64",
               "x86_64": "x64"}.get(platform.machine().lower())
    value = f"{system}-{machine}"
    return value if value in TARGETS else "unknown"

def write_build_info(root, target):
    if target not in TARGETS:
        raise ValueError("Unsupported target")
    root = Path(root)
    commit = None
    if os.environ.get("GITHUB_ACTIONS") == "true":
        commit = os.environ.get("GITHUB_SHA", "")
        actual = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                                capture_output=True, text=True, check=True, timeout=10).stdout.strip()
        if not SHA.fullmatch(commit) or commit != actual:
            raise RuntimeError("Build commit differs from GitHub checkout")
    directory = root / "build"
    directory.mkdir(exist_ok=True)
    path = directory / BUILD_FILE
    path.write_text(json.dumps(dict(version=VERSION, commit=commit, target=target)),
                    encoding="utf-8")
    return path

def read_build_info():
    if not getattr(sys, "frozen", False):
        return dict(version=VERSION, commit=None, target=current_target())
    path = Path(sys._MEIPASS) / BUILD_FILE
    info = json.loads(path.read_text(encoding="utf-8"))
    if (info.get("version") != VERSION or info.get("target") != current_target()
            or info["target"] not in TARGETS
            or (info.get("commit") is not None
                and not SHA.fullmatch(info["commit"]))):
        raise RuntimeError("Invalid packaged build identity")
    return info

def build_label(info):
    return info["version"] + " · " + (info["commit"][:8] if info.get("commit") else "本機／來源碼") + " · " + info["target"]

def positive_id(value):
    return type(value) is int and value > 0

def successful_run(github, workflow, sha):
    data = github.get(PREFIX + "/actions/workflows/" + workflow + "/runs",
                      {"branch": "main", "head_sha": sha, "per_page": 10})
    # Only accept the most recent matching run; never use an earlier success
    # to mask a newer failure or an in-progress re-run.
    matching = [run for run in data["workflow_runs"]
                if run.get("head_sha") == sha and run.get("head_branch") == "main"]
    if not matching:
        return None
    run = max(matching, key=lambda row: row["id"])
    if (not positive_id(run.get("id")) or run.get("status") != "completed"
            or run.get("conclusion") != "success"):
        return None
    return run["id"]

def check_update_candidate(github, info):
    """Return (message, trusted artifact metadata or None). No installation."""
    target, installed = info["target"], info.get("commit")
    if target not in TARGETS:
        return "目前平台沒有對應的 Alpha 封裝", None
    head = github.get(PREFIX + "/branches/main")["commit"]["sha"]
    if not SHA.fullmatch(head):
        raise ValueError("Invalid remote commit")
    if installed == head:
        return "目前已是 main 最新 Commit：" + head[:8], None
    if installed:
        if not SHA.fullmatch(installed):
            raise ValueError("Invalid installed commit")
        comparison = github.get(PREFIX + "/compare/" + installed + "..." + head)
        if comparison.get("status") != "ahead":
            return "目前版本與 main 並非單純升級關係；請手動核對版本", None
    ci = successful_run(github, "ci.yml", head)
    package = successful_run(github, "packages.yml", head)
    if ci is None or package is None:
        return "main " + head[:8] + " 尚未確認一般 CI 及打包均成功", None
    artifacts = github.get(PREFIX + f"/actions/runs/{package}/artifacts", {"per_page": 100})
    matches = [a for a in artifacts["artifacts"]
               if a.get("name") == "CI-AutoPilot-" + target
               and a.get("expired") is False and positive_id(a.get("id"))
               and type(a.get("size_in_bytes")) is int and a["size_in_bytes"] > 0]
    if len(matches) != 1:
        return "已通過 CI，但沒有唯一可用的對應平台下載產物", None
    if github.get(PREFIX + "/branches/main")["commit"]["sha"] != head:
        return "main 在查詢期間更新，請重新檢查", None
    url = f"https://github.com/{REPO}/actions/runs/{package}/artifacts/{matches[0]['id']}"
    prefix = "有較新的 Alpha 建置" if installed else "可用 Alpha 建置（本機 Commit 未知）"
    candidate = dict(url=url, commit=head, target=target, artifact_id=matches[0]["id"],
                     digest=matches[0].get("digest"), size=matches[0]["size_in_bytes"])
    return prefix + "：" + head[:8] + "；一般 CI 及打包成功，尚非正式 Release", candidate

def check_update(github, info):
    message, candidate = check_update_candidate(github, info)
    return message, candidate["url"] if candidate else None
