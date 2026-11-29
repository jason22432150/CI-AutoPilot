"""Prepare a verified package and a separate backup; never replace the live app."""
import hashlib
import hmac
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from artifact_download import can_download
from artifact_verify import LIMIT, verify_artifact
from version_info import current_target

def installed_app():
    if not getattr(sys, "frozen", False):
        return None
    executable = Path(sys.executable).resolve(strict=True)
    if sys.platform == "darwin":
        root = executable.parent.parent.parent
        if (root.name != "CI-AutoPilot.app" or
                executable.relative_to(root).as_posix() != "Contents/MacOS/CI-AutoPilot"):
            return None
    else:
        root = executable.parent
        expected = "CI-AutoPilot.exe" if sys.platform == "win32" else "CI-AutoPilot"
        if root.name != "CI-AutoPilot" or executable.name != expected:
            return None
    if not root.is_dir():
        return None
    return root

def copy_application(source, dest, target):
    if target.startswith("macos-"):
        # Preserve native bundle metadata and resource forks.
        subprocess.run(["/usr/bin/ditto", str(source), str(dest)], check=True, timeout=180)
    else:
        shutil.copytree(source, dest, symlinks=True)

def prepare_update(artifact, parent, candidate, source, installed,
                   copy_app=copy_application):
    if not can_download(candidate) or candidate["target"] != installed.get("target"):
        raise ValueError("更新封裝與目前平台不符，請重新檢查更新")
    if candidate["commit"] == installed.get("commit"):
        raise ValueError("已是相同 Commit")
    target = candidate["target"]
    source = Path(source).resolve(strict=True)
    parent = Path(parent).resolve(strict=True)
    if source.name != ("CI-AutoPilot.app" if target.startswith("macos-") else "CI-AutoPilot"):
        raise ValueError("目前 App 路徑不符合標準封裝")
    if not source.is_dir() or not parent.is_dir() or parent.is_relative_to(source):
        raise ValueError("備份目錄必須位於目前 App 之外")
    work = Path(tempfile.mkdtemp(prefix="CI-AutoPilot-prepare-" + candidate["commit"][:8] + "-", dir=parent))
    try:
        # Work only on a bounded, private copy of the selected artifact. Never
        # unpack the application archive or execute downloaded code.
        private = work / "artifact.part"
        with open(artifact, "rb") as inp, private.open("xb") as out:
            info = os.fstat(inp.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != candidate["size"]:
                raise ValueError("請選擇大小相符的原始 Artifact ZIP")
            remaining = candidate["size"]
            while remaining:
                block = inp.read(min(128 * 1024, remaining))
                if not block:
                    raise ValueError("Artifact 不完整")
                out.write(block)
                remaining -= len(block)
            if inp.read(1):
                raise ValueError("Artifact 大小已變更")
        name = verify_artifact(private, candidate)
        new_dir = work / "new-package"
        new_dir.mkdir()
        with zipfile.ZipFile(private) as archive:
            for member in (name, name + ".sha256"):
                with archive.open(member) as inp, (new_dir / member).open("xb") as out:
                    shutil.copyfileobj(inp, out, 128 * 1024)
        expected = (new_dir / (name + ".sha256")).read_text(encoding="ascii").split()[0]
        with (new_dir / name).open("rb") as file:
            if not hmac.compare_digest(hashlib.file_digest(file, "sha256").hexdigest(), expected):
                raise ValueError("新版封裝寫入後驗證失敗")
        private.unlink()
        backup_dir = work / "old-application"
        backup_dir.mkdir()
        dest = backup_dir / source.name
        copy_app(source, dest, target)
        if not dest.is_dir():
            raise RuntimeError("Backup was not created")
        # Receipt contains no credentials or private project bindings.
        (work / "PREPARED.json").write_text(json.dumps({
            "old_commit": installed.get("commit"), "new_commit": candidate["commit"],
            "target": target, "artifact_sha256": candidate["digest"],
            "package_sha256": expected, "package": name, "backup": source.name,
            "installed": False
        }, indent=2), encoding="utf-8")
        (work / "安裝與復原.txt").write_text(
            "先儲存設定、停止所有任務並完全退出 CI-AutoPilot。\n"
            "保留 old-application 內的舊 App；將 new-package 內的封裝解壓至獨立目錄。\n"
            "確認平台、版本及 SHA-256 後，使用系統檔案管理員手動替換整個 App。\n"
            "若新版無法啟動，退出新版，再以備份的完整舊 App 取代新版。\n"
            "不需搬移或還原家目錄中的設定與 SQLite，避免已領取 CI 事件重播。\n"
            "備份尚未執行實際還原測試；未簽章／公證，不要停用系統安全防護。\n",
            encoding="utf-8")
        return work
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
