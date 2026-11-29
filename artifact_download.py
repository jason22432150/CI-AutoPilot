"""Explicit, cancellable, verified artifact download; never installs updates."""
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from artifact_verify import can_verify, verify_artifact
from github_tls import github_context, NoRedirect
from version_info import PREFIX, SHA, positive_id

class DownloadCancelled(Exception):
    pass

def allowed_storage(url):
    try:
        if not isinstance(url, str) or any(ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in url):
            return False
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
        return (parts.scheme == "https" and parts.username is None and parts.password is None
                and parts.port in (None, 443) and not parts.fragment
                and bool(re.fullmatch(r"[a-z0-9.-]+", host))
                and any(host.endswith(suffix) for suffix in
                        (".blob.core.windows.net", ".actions.githubusercontent.com",
                         ".githubusercontent.com")))
    except (ValueError, TypeError):
        return False

def download_url(opener, artifact_id, token):
    if not positive_id(artifact_id):
        raise ValueError("Artifact ID 無效")
    request = urllib.request.Request("https://api.github.com" + PREFIX +
                                     f"/actions/artifacts/{artifact_id}/zip",
                                     headers={"Authorization": "Bearer " + token,
                                              "Accept": "application/vnd.github+json",
                                              "User-Agent": "CI-AutoPilot",
                                              "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with opener.open(request, timeout=15):
            raise ValueError("GitHub 未回傳預期的下載轉址")
    except urllib.error.HTTPError as exc:
        try:
            if exc.code != 302:
                raise ValueError(f"GitHub 下載授權失敗（HTTP {exc.code}）；請重新檢查更新") from None
            url = exc.headers.get("Location", "")
        finally:
            exc.close()
    if not allowed_storage(url):
        raise ValueError("GitHub 回傳非預期的下載服務；請使用瀏覽器下載") 
    return url

def can_download(candidate):
    return bool(can_verify(candidate) and positive_id(candidate.get("artifact_id"))
                and isinstance(candidate.get("commit"), str) and SHA.fullmatch(candidate["commit"]))

def download_artifact(parent, candidate, token, cancel, progress=lambda received, total: None):
    if not can_download(candidate):
        raise ValueError("缺少有效的下載資訊；請重新檢查更新")
    if cancel.is_set():
        raise DownloadCancelled()
    parent = Path(parent).resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("請選擇有效的下載目錄")
    if not token:
        raise ValueError("需要 GitHub 讀取授權")
    # Disable automatic redirects for both requests. The storage request is a
    # fresh request with no Authorization, Cookie or API token header.
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=github_context()))
    url = download_url(opener, candidate["artifact_id"], token)
    if cancel.is_set():
        raise DownloadCancelled()
    work = Path(tempfile.mkdtemp(prefix="CI-AutoPilot-" + candidate["commit"][:8] + "-", dir=parent))
    temporary = work / "download.part"
    result = work / ("CI-AutoPilot-" + candidate["target"] + "-artifact.zip")
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "CI-AutoPilot",
                                                       "Accept-Encoding": "identity"})
        received = 0
        total = candidate["size"]
        deadline = time.monotonic() + 180
        progress(0, total)
        with opener.open(request, timeout=15) as response, temporary.open("xb") as output:
            if response.status != 200:
                raise ValueError("下載服務未回傳完整檔案")
            length = response.headers.get("Content-Length")
            if length is not None and int(length) != total:
                raise ValueError("下載服務回傳的檔案大小不符")
            while True:
                if cancel.is_set():
                    raise DownloadCancelled()
                if time.monotonic() >= deadline:
                    raise ValueError("下載超過時間上限")
                block = response.read(min(128 * 1024, total - received + 1))
                if not block:
                    break
                received += len(block)
                if received > total:
                    raise ValueError("下載檔超出預期大小")
                output.write(block)
                progress(received, total)
            output.flush()
        if received != total:
            raise ValueError("下載未完成或檔案大小不符")
        if cancel.is_set():
            raise DownloadCancelled()
        verify_artifact(temporary, candidate)
        if cancel.is_set():
            raise DownloadCancelled()
        temporary.rename(result)
        return result
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
