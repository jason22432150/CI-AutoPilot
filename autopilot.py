"""Single-user GitHub Actions monitor. No browser scraping or automatic submission."""
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from dataclasses import dataclass

STOP = {"HUMAN_REQUIRED", "COMPLETED", "CONTEXT_LIMIT", "BLOCKED"}
TAGS = STOP | {"CONTINUE", "WAIT_CI"}

def parse_status(text):
    lines = text.strip().splitlines()
    if not lines:
        return None
    match = re.fullmatch(r"\[AUTO:([A-Z_]+)\]", lines[-1].strip())
    return match[1] if match and match[1] in TAGS else None

def valid_chat_url(url):
    try:
        u = urllib.parse.urlsplit(url)
        return (u.scheme == "https" and u.netloc == "chatgpt.com"
                and bool(re.fullmatch(r"/(?:g/[^/]+/)?c/[A-Za-z0-9-]+/?", u.path)))
    except ValueError:
        return False

def validate(repo, branch, ids, url):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Repository 格式必須為 owner/repo")
    if not branch or not ids or any(i <= 0 for i in ids):
        raise ValueError("請填寫分支及至少一個正整數 Workflow ID")
    if not valid_chat_url(url):
        raise ValueError("請填寫有效的 https://chatgpt.com 對話網址")

def get_token():
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        return token.strip()
    try:
        p = subprocess.run(["gh", "auth", "token"], capture_output=True,
                           text=True, timeout=10, check=True)
        if p.stdout.strip():
            return p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    raise RuntimeError("請先 gh auth login，或設定 GH_TOKEN")

class GitHub:
    def __init__(self, token):
        self.token = token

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
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)

    def snapshot(self, repo, branch):
        path = "/repos/" + repo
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
            raise RuntimeError("分支更新中，下一輪重新查詢")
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
