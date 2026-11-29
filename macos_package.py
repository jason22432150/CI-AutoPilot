"""Native macOS extraction for trusted CI packages, not arbitrary archives.

Runtime callers must first authenticate the artifact against GitHub metadata
and use a private copy. The bounded extraction check must pass first.
"""
import hashlib
import os
import stat
import subprocess
import sys
import shutil
import tempfile
from pathlib import Path
from update_stage import stage_package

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

def compare_bundle_manifest(source, extracted):
    original = bundle_manifest(source)
    restored = bundle_manifest(extracted)
    if original != restored:
        changed = sorted(k for k in original.keys() | restored.keys()
                         if original.get(k) != restored.get(k))
        raise RuntimeError("Native bundle differs after extraction: " + ", ".join(changed[:10]))
def verify_signature(app):
    # Strict verification checks integrity, not Developer ID or notarization.
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict",
                    str(app)], check=True, timeout=90)

def verify_native_bundle(source, extracted):
    compare_bundle_manifest(source, extracted)
    for app in (source, extracted):
        verify_signature(app)

def stage_verified_macos(package, parent, target):
    """Stage an already authenticated, private CI archive.

    Bounded extraction is a reference tree only. Native extraction preserves
    metadata; compare data forks, structure and links before any execution.
    Never strip quarantine, re-sign or override Gatekeeper.
    """
    if sys.platform != "darwin" or target not in {"macos-arm64", "macos-x64"}:
        raise ValueError("Native macOS staging requires a macOS target and host")
    parent = Path(parent).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix=".ci-autopilot-reference-", dir=parent) as ref:
        reference = stage_package(package, ref, target)
        native = Path(tempfile.mkdtemp(prefix=".ci-autopilot-native-", dir=parent))
        try:
            restored = native_extract_generated(package, native)
            compare_bundle_manifest(reference, restored)
            verify_signature(restored)
            return restored
        except BaseException:
            shutil.rmtree(native, ignore_errors=True)
            raise
