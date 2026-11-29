"""Internal, bounded staging extraction for CI-created application packages.

Does not authenticate an archive, install, launch or replace a live app.
Callers must verify the archive against independently trusted metadata.
"""
import os
import posixpath
import shutil
import stat
import tarfile
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from version_info import TARGETS

MAX_MEMBERS = 20000
MAX_TOTAL = 1024 * 1024 * 1024
MAX_FILE = 256 * 1024 * 1024

@dataclass
class Member:
    path: str
    kind: str
    size: int
    mode: int
    source: object
    link: str = ""

def clean_path(name):
    if not isinstance(name, str) or "\\" in name or "\x00" in name:
        raise ValueError("Invalid archive path")
    name = name.rstrip("/")
    parts = name.split("/")
    if not name or any(p in ("", ".", "..") or ":" in p for p in parts):
        raise ValueError("Invalid archive path")
    return name

def path_key(path, target):
    if target.startswith(("macos-", "windows-")):
        return unicodedata.normalize("NFC", path).casefold()
    return path

def validate_windows(path):
    for part in path.split("/"):
        stem = part.split(".")[0].upper()
        if (part.endswith((" ", ".")) or any(c in '<>"|?*' or ord(c) < 32 for c in part)
                or stem in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                or stem in {f"{p}{i}" for p in ("COM", "LPT") for i in "123456789¹²³"}):
            raise ValueError("Unsafe Windows filename")

def link_path(member, root):
    value = member.link
    if not value or value.startswith("/") or "\\" in value or ":" in value or "\x00" in value:
        raise ValueError("Invalid link target")
    if member.kind == "hardlink":
        result = clean_path(value)
    else:
        result = posixpath.normpath(posixpath.join(posixpath.dirname(member.path), value))
    if result != root and not result.startswith(root + "/"):
        raise ValueError("Link escapes application root")
    return result

def members_zip(archive, target):
    result = []
    infos = archive.infolist()
    if len(infos) > MAX_MEMBERS:
        raise ValueError("Too many archive members")
    total = 0
    for item in infos:
        # ZipInfo normalizes backslashes on Windows and truncates NULs.
        # Reject the original central-directory name before interpreting it.
        path = clean_path(item.orig_filename)
        if item.filename != item.orig_filename:
            raise ValueError("ZIP filename was normalized")
        mode = item.external_attr >> 16
        filetype = stat.S_IFMT(mode)
        if item.flag_bits & 1 or item.file_size > MAX_FILE:
            raise ValueError("Unsupported ZIP member")
        total += item.file_size
        if total > MAX_TOTAL:
            raise ValueError("Expanded package too large")
        kind = "dir" if item.is_dir() else "link" if stat.S_ISLNK(mode) else "file"
        if filetype not in (0, stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK):
            raise ValueError("Unsupported ZIP member type")
        if kind == "dir" and (filetype not in (0, stat.S_IFDIR) or item.file_size):
            raise ValueError("Invalid ZIP directory")
        if kind == "file" and filetype not in (0, stat.S_IFREG):
            raise ValueError("Invalid ZIP file")
        if target.startswith("macos-") and (path == "__MACOSX" or path.startswith("__MACOSX/")):
            # AppleDouble is deliberately not restored by this CI staging
            # implementation. No native installer is exposed yet.
            if kind not in ("dir", "file"):
                raise ValueError("Unexpected AppleDouble member")
            continue
        link = ""
        if kind == "link":
            if item.file_size > 4096:
                raise ValueError("Oversized symlink")
            link = archive.read(item).decode("utf-8")
        result.append(Member(path, kind, item.file_size, mode, item, link))
    return result

def members_tar(archive):
    result = []
    total = 0
    for item in archive:
        if len(result) >= MAX_MEMBERS or item.size < 0 or item.size > MAX_FILE:
            raise ValueError("Archive member limit exceeded")
        total += item.size
        if total > MAX_TOTAL:
            raise ValueError("Expanded package too large")
        if item.isdir():
            kind = "dir"
        elif item.issym():
            kind = "link"
        elif item.islnk():
            kind = "hardlink"
        elif item.isreg() and not item.issparse():
            kind = "file"
        else:
            raise ValueError("Unsupported TAR member")
        result.append(Member(clean_path(item.name), kind, item.size, item.mode, item, item.linkname))
    return result

def validate_members(items, root, target):
    paths, keys = {}, {}
    for item in items:
        if item.path != root and not item.path.startswith(root + "/"):
            raise ValueError("Unexpected application root")
        if item.path == root and item.kind != "dir":
            raise ValueError("Application root is not a directory")
        if target.startswith("windows-"):
            validate_windows(item.path)
            if item.kind in ("link", "hardlink"):
                raise ValueError("Windows links not supported")
        key = path_key(item.path, target)
        if key in keys:
            raise ValueError("Duplicate or case-colliding archive paths")
        keys[key] = item.path
        paths[item.path] = item
    if not paths:
        raise ValueError("Empty package")
    # Reject any file/link used as a parent, even if it appears after a child.
    # Detect case/normalization collisions involving implicit directories too.
    for item in items:
        for parent in PurePosixPath(item.path).parents:
            name = str(parent)
            if name == ".":
                continue
            key = path_key(name, target)
            if key in keys and keys[key] != name:
                raise ValueError("Colliding parent path")
            keys[key] = name
            if name in paths and paths[name].kind != "dir":
                raise ValueError("Non-directory archive ancestor")
        if item.kind in ("link", "hardlink"):
            dest = link_path(item, root)
            if item.kind == "hardlink" and (dest not in paths or paths[dest].kind != "file"):
                raise ValueError("Hardlink must reference a regular archive file")

def executable_path(app, target):
    if target.startswith("macos-"):
        return app / "Contents" / "MacOS" / "CI-AutoPilot"
    return app / ("CI-AutoPilot.exe" if target.startswith("windows-") else "CI-AutoPilot")

def unpack(archive, items, work, root, target, is_zip):
    validate_members(items, root, target)
    for item in items:
        dest = work / item.path
        if item.kind == "dir":
            dest.mkdir(parents=True, exist_ok=True)
        elif item.kind == "file":
            dest.parent.mkdir(parents=True, exist_ok=True)
            reader = archive.open(item.source) if is_zip else archive.extractfile(item.source)
            with reader as inp, dest.open("xb") as out:
                remaining = item.size
                while remaining:
                    block = inp.read(min(128 * 1024, remaining))
                    if not block:
                        raise ValueError("Truncated package member")
                    out.write(block)
                    remaining -= len(block)
                if inp.read(1):
                    raise ValueError("Oversized package member")
            dest.chmod(0o755 if item.mode & 0o111 else 0o644)
    for item in items:
        dest = work / item.path
        if item.kind == "hardlink":
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.link(work / link_path(item, root), dest)
        elif item.kind == "link":
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.symlink_to(item.link)
    app = work / root
    for item in items:
        if item.kind == "link":
            # No writes follow links. Reject dangling, cyclic, or escaping
            # chains, including traversal through another symlink.
            if not (work / item.path).resolve(strict=True).is_relative_to(app):
                raise ValueError("Symlink chain escapes application")
    exe = executable_path(app, target)
    if not exe.is_file() or not exe.resolve(strict=True).is_relative_to(app):
        raise ValueError("Missing application executable")
    if not target.startswith("windows-") and not os.access(exe, os.X_OK):
        raise ValueError("Application executable permission missing")
    return app

def stage_package(package, parent, target):
    """Extract into a unique private directory; caller owns returned tree."""
    if target not in TARGETS:
        raise ValueError("Unsupported platform")
    parent = Path(parent).resolve(strict=True)
    package = Path(package)
    if not package.is_file() or package.stat().st_size > MAX_FILE:
        raise ValueError("Invalid package file")
    work = Path(tempfile.mkdtemp(prefix=".ci-autopilot-extract-", dir=parent))
    root = "CI-AutoPilot.app" if target.startswith("macos-") else "CI-AutoPilot"
    try:
        if target.startswith("linux-"):
            with tarfile.open(package, "r:gz") as archive:
                return unpack(archive, members_tar(archive), work, root, target, False)
        with zipfile.ZipFile(package) as archive:
            return unpack(archive, members_zip(archive, target), work, root, target, True)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
