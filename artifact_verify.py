"""Verify a manually downloaded GitHub Actions artifact without extracting it."""
import hashlib
import hmac
import os
import re
import stat
import zipfile
from version_info import TARGETS

LIMIT = 256 * 1024 * 1024
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")

def can_verify(candidate):
    return bool(candidate and isinstance(candidate.get("digest"), str)
                and DIGEST.fullmatch(candidate["digest"])
                and type(candidate.get("size")) is int and 0 < candidate["size"] <= LIMIT
                and candidate.get("target") in TARGETS)

def verify_artifact(path, candidate):
    if not can_verify(candidate):
        raise ValueError("缺少可信的 Artifact SHA-256 或封裝資訊；請重新檢查更新")
    target = candidate["target"]
    name = "CI-AutoPilot-" + target + (".tar.gz" if target.startswith("linux") else ".zip")
    with open(path, "rb") as file:
        st = os.fstat(file.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != candidate["size"]:
            raise ValueError("外層 ZIP 大小不符；請選擇未解壓的原始下載檔")
        digest = hashlib.file_digest(file, "sha256").hexdigest()
        if not hmac.compare_digest(digest, candidate["digest"][7:]):
            raise ValueError("外層 ZIP SHA-256 不符；請勿安裝")
        file.seek(0)
        with zipfile.ZipFile(file) as archive:
            items = archive.infolist()
            if len(items) != 2 or {item.filename for item in items} != {name, name+".sha256"}:
                raise ValueError("封裝內容不符合預期；請勿安裝")
            package = archive.getinfo(name)
            checksum = archive.getinfo(name+".sha256")
            for item in items:
                mode = item.external_attr >> 16
                if item.is_dir() or stat.S_ISLNK(mode) or item.flag_bits & 1:
                    raise ValueError("不支援的封裝項目")
            if not 0 < package.file_size <= LIMIT or not 0 < checksum.file_size <= 512:
                raise ValueError("封裝大小不符合限制")
            expected = archive.read(checksum).decode("ascii").strip()
            match = re.fullmatch(r"([a-f0-9]{64})  " + re.escape(name), expected)
            if not match:
                raise ValueError("內層校驗檔格式錯誤")
            with archive.open(package) as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if not hmac.compare_digest(actual, match[1]):
                raise ValueError("內層封裝 SHA-256 不符；請勿安裝")
    return name
