"""Single-user GitHub Actions monitor. No browser scraping or automatic submission."""
import json
import os
import re
import subprocess
import shutil
import sys
import urllib.parse
import urllib.request
import urllib.error
import time
import socket
import ssl
from github_tls import github_context, NoRedirect
from email.utils import parsedate_to_datetime
from dataclasses import dataclass

STOP = {"HUMAN_REQUIRED", "COMPLETED", "CONTEXT_LIMIT", "BLOCKED"}
TAGS = STOP | {"CONTINUE", "WAIT_CI"}

def parse_status(text):
    lines = text.strip().splitlines()
    if not lines:
        return None
    match = re.fullmatch(r"\[AUTO:([A-Z_]+)\]", lines[-1].strip())
    return match[1] if match and match[1] in TAGS else None

def normalize_repo(value):
    """Accept a repository name or its HTTPS GitHub page; never follow user URLs."""
    value = value.strip()
    if value.startswith("https://"):
        parts = urllib.parse.urlsplit(value)
        if parts.netloc.lower() != "github.com":
            raise ValueError("請輸入 github.com 的專案網址")
        # Accept the repo home or Actions page, not arbitrary URL paths.
        match = re.fullmatch(r"/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?:/actions)?/?", parts.path)
        if not match:
            raise ValueError("請輸入 GitHub 專案首頁或 Actions 網址")
        value = match[1]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value):
        raise ValueError("請輸入 GitHub 專案網址或 owner/repo，例如 owner/project")
    owner, name = value.split("/")
    if owner in {".", ".."} or name in {".", ".."}:
        raise ValueError("GitHub 專案名稱無效")
    return value

def parse_workflow_ids(value):
    if not value.strip():
        raise ValueError("尚未選擇 Workflow；請先按「選擇分支與 CI」，勾選至少一個 CI")
    items = [item.strip() for item in value.replace("，", ",").split(",")]
    if any(not re.fullmatch(r"[0-9]{1,20}", item) or int(item) <= 0 for item in items):
        raise ValueError("Workflow ID 必須為正整數，以逗號分隔；也可按「選擇分支與 CI」")
    return frozenset(int(item) for item in items)

def valid_chat_url(url):
    try:
        u = urllib.parse.urlsplit(url)
        return (u.scheme == "https" and u.netloc == "chatgpt.com"
                and bool(re.fullmatch(r"/(?:g/[^/]+/)?c/[A-Za-z0-9-]+/?", u.path)))
    except ValueError:
        return False

def validate(repo, branch, ids, url):
    normalize_repo(repo)
    if not branch or not ids or any(i <= 0 for i in ids):
        raise ValueError("請填寫分支及至少一個正整數 Workflow ID")
    if not valid_chat_url(url):
        raise ValueError("請填寫有效的 https://chatgpt.com 對話網址")

def get_token():
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        return token.strip()
    gh = shutil.which("gh")
    if not gh and sys.platform == "darwin":
        # Finder-launched apps may not inherit the Homebrew shell PATH.
        gh = next((path for path in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh")
                   if os.path.isfile(path) and os.access(path, os.X_OK)), None)
    if not gh:
        raise RuntimeError("找不到 GitHub CLI；請安裝 gh 並登入，或設定 GH_TOKEN")
    try:
        p = subprocess.run([gh, "auth", "token"], capture_output=True,
                           text=True, timeout=10, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                           if os.name == "nt" else 0)
        if p.stdout.strip():
            return p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    raise RuntimeError("請先 gh auth login，或設定 GH_TOKEN")

class BranchMoved(RuntimeError):
    pass

def retry_delay(exc, attempt, now=None):
    """Return retry delay in seconds, or None for permanent/long-limit errors."""
    if attempt > 5:
        return None
    backoff = min(300, 15 * 2 ** (attempt - 1))
    if isinstance(exc, urllib.error.HTTPError):
        headers = exc.headers or {}
        limited = exc.code == 429 or (exc.code == 403 and (
            headers.get("X-RateLimit-Remaining") == "0" or headers.get("Retry-After")))
        if not limited and exc.code not in (408, 500, 502, 503, 504):
            return None
        now = time.time() if now is None else now
        waits = [backoff]
        value = headers.get("Retry-After")
        if value:
            try:
                waits.append(float(value))
            except ValueError:
                try:
                    waits.append(parsedate_to_datetime(value).timestamp() - now)
                except (ValueError, TypeError, OverflowError):
                    pass
        if headers.get("X-RateLimit-Remaining") == "0":
            try:
                waits.append(float(headers["X-RateLimit-Reset"]) - now + 1)
            except (KeyError, ValueError, TypeError):
                waits.append(60)
        elif limited and not value:
            waits.append(60)
        delay = max(waits)
        return delay if delay <= 3600 else None
    if isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError, BranchMoved)):
        # Certificate errors and other local TLS failures are not retried.
        import ssl
        if isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, ssl.SSLError):
            return None
        return backoff
    return None

class GitHub:
    def __init__(self, token):
        self.token = token
        self._context = None
        self._opener = None

    def get(self, path, params=None):
        url = "https://api.github.com" + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + self.token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "CI-AutoPilot"
        })
        if self._context is None:
            self._context = github_context()
        if self._opener is None:
            self._opener = urllib.request.build_opener(
                NoRedirect(), urllib.request.HTTPSHandler(context=self._context))
        try:
            with self._opener.open(request, timeout=15) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400:
                exc.close()
                raise RuntimeError("GitHub API 回傳非預期轉址；請確認專案名稱或網路設定。"
                                   "程式未將授權傳送至轉址目的地。") from None
            raise
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise RuntimeError("GitHub HTTPS 憑證驗證失敗；請檢查系統日期、網路代理或受信任 CA 設定。"
                                   "程式未停用憑證驗證。") from None
            raise
        except ssl.SSLCertVerificationError:
            raise RuntimeError("GitHub HTTPS 憑證驗證失敗；請檢查系統日期、網路代理或受信任 CA 設定。"
                               "程式未停用憑證驗證。") from None

    def discover(self, repo):
        prefix = "/repos/" + normalize_repo(repo)
        def collect(endpoint, key=None):
            items = []
            for page in range(1, 11):
                data = self.get(prefix + endpoint, {"per_page": 100, "page": page})
                batch = data[key] if key else data
                items.extend(batch)
                if len(batch) < 100:
                    return items
            raise RuntimeError("清單過多，請手動填寫分支與 Workflow ID")
        branches = sorted({item["name"] for item in collect("/branches")})
        workflows = [item for item in collect("/actions/workflows", "workflows")
                     if item.get("state") == "active"]
        workflows.sort(key=lambda item: (item["name"].casefold(), item["id"]))
        return branches, workflows

    def recent_workflow_branches(self, repo):
        """Advisory sample only; absence is not proof of branch incompatibility."""
        path = "/repos/" + normalize_repo(repo) + "/actions/runs"
        data = self.get(path, {"per_page": 100, "page": 1})
        result = {}
        for run in data["workflow_runs"]:
            workflow = run.get("workflow_id")
            branch = run.get("head_branch")
            if isinstance(workflow, int) and isinstance(branch, str) and branch:
                names = result.setdefault(workflow, [])
                if branch not in names:
                    names.append(branch)
        return result

    def snapshot(self, repo, branch):
        path = "/repos/" + normalize_repo(repo)
        ref = urllib.parse.quote(branch, safe="")
        sha = self.get(path + "/branches/" + ref)["commit"]["sha"]
        runs = []
        for page in range(1, 11):
            data = self.get(path + "/actions/runs", {
                "branch": branch, "head_sha": sha, "per_page": 100, "page": page
            })
            batch = data["workflow_runs"]
            runs.extend(batch)
            if len(batch) < 100:
                break
            if page == 10:
                raise RuntimeError("CI 結果過多，無法安全確認完整性")
        if self.get(path + "/branches/" + ref)["commit"]["sha"] != sha:
            raise BranchMoved("分支更新中，下一輪重新查詢")
        return sha, runs

@dataclass
class Gate:
    expected: frozenset
    candidate: tuple | None = None
    announced: tuple | None = None

    def observe(self, sha, runs):
        key = completed_key(self.expected, sha, runs)
        if key is None:
            self.candidate = None
            return False
        if self.candidate != key:
            self.candidate = key
            return False
        if self.announced == key:
            return False
        self.announced = key
        return True

def completed_key(expected, sha, runs):
    """Stable event identity, or None if any expected workflow is missing or unfinished."""
    selected = [r for r in runs if r.get("head_sha") == sha
                and r.get("workflow_id") in expected]
    if not expected or {r["workflow_id"] for r in selected} != expected:
        return None
    if any(r.get("status") != "completed" or not r.get("conclusion") for r in selected):
        return None
    return (sha, tuple(sorted((r["id"], r.get("run_attempt", 1), r["conclusion"])
                              for r in selected)))

def workflow_summary(expected, sha, runs):
    """Describe each required workflow on this SHA; missing is never completed."""
    groups = {workflow: [] for workflow in expected}
    for run in runs:
        if run.get("head_sha") == sha and run.get("workflow_id") in groups:
            groups[run["workflow_id"]].append(run)
    counts = dict(missing=0, queued=0, running=0, other=0, success=0, failure=0, neutral=0)
    for items in groups.values():
        if not items:
            counts["missing"] += 1
        elif all(r.get("status") == "completed" and r.get("conclusion") for r in items):
            conclusions = {r["conclusion"] for r in items}
            if conclusions - {"success", "neutral", "skipped"}:
                counts["failure"] += 1
            elif conclusions == {"success"}:
                counts["success"] += 1
            else:
                counts["neutral"] += 1
        elif any(r.get("status") == "in_progress" for r in items):
            counts["running"] += 1
        elif any(r.get("status") in {"queued", "requested", "pending", "waiting"} for r in items):
            counts["queued"] += 1
        else:
            counts["other"] += 1
    done = counts["success"] + counts["failure"] + counts["neutral"]
    parts = [f"{sha[:8]}：Workflow 完成 {done}/{len(expected)}"]
    for key, label in (("success", "成功"), ("failure", "非成功"), ("neutral", "略過／中立"),
                       ("queued", "排隊／等待"), ("running", "執行中"),
                       ("other", "尚未完成"), ("missing", "尚無執行紀錄")):
        if counts[key]:
            parts.append(f"{label} {counts[key]}")
    if counts["missing"]:
        parts.append("請確認分支與 Workflow 觸發條件（也可能尚未觸發）")
    return "；".join(parts)

def branch_advice(branch, selected, recent):
    """Only flag absence within the limited recent sample."""
    if not selected:
        return "請至少選擇一個 Workflow"
    if recent is None:
        return "最近執行紀錄無法取得；仍可手動選擇"
    missing = [str(i) for i in sorted(selected) if branch not in recent.get(i, ())]
    if missing:
        return "提醒：最近 100 筆執行未見此分支的 Workflow " + ", ".join(missing) + "；不代表無法觸發"
    return "最近執行紀錄中已見所有選取 Workflow 在此分支執行；不保證每次 Commit 都會觸發"
