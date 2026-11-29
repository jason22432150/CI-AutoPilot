"""Local project settings; no credentials are persisted."""
import json
import os
import tempfile
import re
from pathlib import Path
from uuid import uuid4

DEFAULTS = {"branch": "main", "max_rounds": "50", "max_failures": "5",
            "poll_interval": "30", "message": "繼續下一步", "notifications": "1",
            "agent_session": "", "agent_workspace": "", "agent_write": "0"}
FIELDS = ("repo", "branch", "ids", "url", "max_rounds", "max_failures",
          "poll_interval", "message", "notifications", "agent_session", "agent_workspace", "agent_write")

def monitor_options(config):
    raw = config.get("poll_interval", DEFAULTS["poll_interval"])
    if not re.fullmatch(r"[0-9]{1,5}", raw.strip()):
        raise ValueError("監控間隔必須為整數秒數（15 至 300）")
    interval = int(raw)
    message = config.get("message", DEFAULTS["message"]).strip()
    if not 15 <= interval <= 300:
        raise ValueError("監控間隔必須介於 15 至 300 秒")
    if not message or len(message) > 2000:
        raise ValueError("續接文字必須介於 1 至 2000 字元")
    if config.get("notifications", "1") not in {"0", "1"}:
        raise ValueError("通知設定必須為 0 或 1")
    return interval, message

def limits(config):
    values = []
    for key in ("max_rounds", "max_failures"):
        raw = config.get(key, DEFAULTS[key])
        if not re.fullmatch(r"[0-9]{1,5}", raw.strip()):
            raise ValueError("續接上限及連敗上限必須為正整數")
        value = int(raw)
        if not 1 <= value <= 10000:
            raise ValueError("輪數及連續失敗上限必須介於 1 至 10000")
        values.append(value)
    return tuple(values)

def new_project(values=None):
    values = values or {}
    return {"id": uuid4().hex, **{
        k: str(values.get(k, DEFAULTS.get(k, ""))) for k in FIELDS
    }}

def load_projects(path):
    path = Path(path)
    if not path.exists():
        return [new_project()]
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("設定檔格式錯誤")
    # M01 settings migration.
    if "projects" not in data:
        return [new_project(data)]
    if data.get("version") != 1 or not isinstance(data["projects"], list):
        raise ValueError("不支援的設定檔版本")
    result = []
    seen = set()
    for item in data["projects"]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError("專案設定格式錯誤")
        if not item["id"] or item["id"] in seen:
            raise ValueError("專案 ID 重複或空白")
        item = {**DEFAULTS, **item}
        if any(not isinstance(item.get(k), str) for k in FIELDS):
            raise ValueError("專案欄位必須為文字")
        seen.add(item["id"])
        result.append({"id": item["id"], **{k: item[k] for k in FIELDS}})
    return result or [new_project()]

def save_projects(path, projects):
    path = Path(path)
    payload = {"version": 1, "projects": [
        {"id": p["id"], **{k: p[k] for k in FIELDS}} for p in projects
    ]}
    fd, tmp = tempfile.mkstemp(prefix=".ci-autopilot-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def binding_conflict(active, candidate):
    """One active task per repository/branch and per conversation."""
    def conversation(url):
        # Both /c/ID and /g/.../c/ID refer to the conversation ID.
        from urllib.parse import urlsplit
        return urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1].lower()
    for p in active:
        if (p["repo"].lower(), p["branch"]) == (candidate["repo"].lower(), candidate["branch"]):
            return True
        if p.get("_mode") == candidate.get("_mode") == "agent":
            if (p["agent_session"].lower() == candidate["agent_session"].lower()
                    or Path(p["agent_workspace"]).resolve() == Path(candidate["agent_workspace"]).resolve()):
                return True
        elif p.get("_mode") != "agent" and candidate.get("_mode") != "agent":
            if conversation(p["url"]) == conversation(candidate["url"]):
                return True
    return False
