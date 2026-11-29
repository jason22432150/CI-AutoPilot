"""macOS native round-trip validation for locally generated CI archives only.

This is a build-time check, not an extractor for arbitrary downloaded ZIPs.
The separate bounded extraction check must pass before native extraction.
"""
import hashlib
import os
import stat
import subprocess
import sys
from pathlib import Path

def native_extract_generated(archive, destination):
    if sys.platform != "darwin":
        raise RuntimeError("Native macOS extraction requires macOS")
    archive = Path(archive).resolve(strict=True)
    destination = Path(destination).resolve(strict=True)
    if not destination.is_dir() or any(destination.iterdir()):
        raise ValueError("Native extraction requires an empty private directory")
    subprocess.run(["/usr/bin/ditto", "-x", "-k", "--rsrc", "--extattr",
                    str(archive), str(destination)], check=True, timeout=180)
    entries = list(destination.iterdir())
    if len(entries) != 1 or entries[0].name != "CI-AutoPilot.app":
        raise ValueError("Unexpected native extraction layout")
    app = entries[0]
    if app.is_symlink() or not app.is_dir():
        raise ValueError("Missing native app bundle")
    return app

def bundle_manifest(root):
    """Compare data forks, directory structure, link targets and executable bits."""
    root = Path(root).resolve(strict=True)
    result = {}
    def walk(directory):
        for path in sorted(directory.iterdir(), key=lambda p: p.name):
            key = path.relative_to(root).as_posix()
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                if not path.resolve(strict=True).is_relative_to(root):
                    raise ValueError("Bundle symlink escapes root: " + key)
                result[key] = ("link", os.readlink(path))
            elif stat.S_ISDIR(info.st_mode):
                result[key] = ("dir",)
                walk(path)
            elif stat.S_ISREG(info.st_mode):
                with path.open("rb") as handle:
                    digest = hashlib.file_digest(handle, "sha256").hexdigest()
                result[key] = ("file", info.st_size, info.st_mode & 0o111, digest)
            else:
                raise ValueError("Unexpected bundle member: " + key)
    walk(root)
    return result

def verify_native_bundle(source, extracted):
    original = bundle_manifest(source)
    restored = bundle_manifest(extracted)
    if original != restored:
        changed = sorted(k for k in original.keys() | restored.keys()
                         if original.get(k) != restored.get(k))
        raise RuntimeError("Native bundle differs after extraction: " + ", ".join(changed[:10]))
    # PyInstaller's macOS bundles have an ad-hoc signature by default.
    # Strict verification checks integrity, not Developer ID or notarization.
    for app in (source, extracted):
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict",
                        str(app)], check=True, timeout=90)
