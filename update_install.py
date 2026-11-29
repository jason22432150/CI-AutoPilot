"""Internal offline installer orchestration; no public installer entry point.

Call from an independent process, not an installed application. All legacy or
non-cooperating instances must already be closed. No user data migration.
"""
import os
import shutil
import stat
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path

from artifact_download import can_download
from artifact_verify import verify_artifact
from desktop_lock import desktop_lock
from update_stage import stage_package, executable_path
from macos_package import stage_verified_macos, verify_signature
from update_swap import replace_offline, real_directory
from version_info import SHA, TARGETS, check_update_candidate, current_target

def health_check(app, target, commit):
    if target.startswith("macos-"):
        verify_signature(app)
    exe = executable_path(app, target)
    if not exe.is_file() or not exe.resolve(strict=True).is_relative_to(app.resolve(strict=True)):
        raise ValueError("Missing application executable")
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in {"GH_TOKEN", "GITHUB_TOKEN", "PYTHONPATH", "PYTHONHOME",
                                "LD_PRELOAD", "LD_LIBRARY_PATH", "LD_LIBRARY_PATH_ORIG"}
           and not k.upper().startswith(("_PYI_", "DYLD_"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.run([str(exe), "--verify-build", commit], cwd=app.parent,
                   env=env, timeout=60, check=True)

def copy_verified_package(artifact, work, candidate):
    private = work / "artifact.zip"
    with open(artifact, "rb") as source, private.open("xb") as dest:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size != candidate["size"]:
            raise ValueError("Artifact size mismatch")
        remaining = candidate["size"]
        while remaining:
            block = source.read(min(128 * 1024, remaining))
            if not block:
                raise ValueError("Artifact truncated")
            dest.write(block)
            remaining -= len(block)
        if source.read(1):
            raise ValueError("Artifact grew")
    name = verify_artifact(private, candidate)
    package = work / name
    with zipfile.ZipFile(private) as archive, archive.open(name) as source, package.open("xb") as dest:
        shutil.copyfileobj(source, dest, 128 * 1024)
    return package

def install_candidate(github, artifact, live, installed, expected_commit, *, home=None,
                      check=health_check):
    """Internal cross-platform offline transaction, not a public command.

    macOS uses native extraction and strict signature integrity checks.
    The lifetime lock excludes cooperating desktop versions only. Preserve
    the swap journal and surviving trees on failed replacement.
    """
    target, old = installed.get("target"), installed.get("commit")
    if (target != current_target() or target not in TARGETS
            or not isinstance(old, str) or not SHA.fullmatch(old)
            or not isinstance(expected_commit, str) or not SHA.fullmatch(expected_commit)
            or old == expected_commit):
        raise ValueError("Unsupported offline update or unknown installed identity")
    live = Path(live).absolute()
    native = target.startswith("macos-")
    if live.name != ("CI-AutoPilot.app" if native else "CI-AutoPilot") or not real_directory(live):
        raise ValueError("Invalid application directory")
    live = live.parent.resolve(strict=True) / live.name
    parent = live.parent
    with desktop_lock(home):
        # Local receipts and user-supplied hashes are not trust anchors.
        _, candidate = check_update_candidate(github, installed)
        if (not can_download(candidate) or candidate["commit"] != expected_commit
                or candidate["target"] != target):
            raise ValueError("Verified update changed or is unavailable")
        check(live, target, old)
        with tempfile.TemporaryDirectory(prefix=".ci-autopilot-input-", dir=parent) as temp:
            package = copy_verified_package(artifact, Path(temp), candidate)
            staged = (stage_verified_macos if native else stage_package)(package, temp, target)
            sibling = parent / (".ci-autopilot-stage-" + uuid.uuid4().hex + (".app" if native else ""))
            if sibling.exists() or sibling.is_symlink():
                raise RuntimeError("Unexpected staging collision")
            staged.rename(sibling)
            # The outer lifetime lock remains held for both renames, all
            # health checks and any rollback. No callback releases it.
            return replace_offline(live, sibling,
                                   lambda path: check(path, target, expected_commit),
                                   assert_exclusive=lambda: None)
