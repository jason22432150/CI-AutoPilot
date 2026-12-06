"""Explicit per-user registration of the source-mode macOS Chrome host."""
import argparse
import json
import os
import shlex
import stat
import sys
from pathlib import Path
from native_host import HOST_NAME, expected_origin

MANIFEST = HOST_NAME + ".json"
DESCRIPTION = "CI-AutoPilot Web Companion (hello, handoff, status report)"
# Exact historical description from the 0.1.1/0.1.2 source installer.
LEGACY_DESCRIPTION = "CI-AutoPilot Web Companion (hello handshake only)"


def paths(home):
    home = Path(home).resolve(strict=True)
    support = home / "Library" / "Application Support"
    return (support / "Google" / "Chrome" / "NativeMessagingHosts" / MANIFEST,
            support / "CI-AutoPilot-NativeHost")


def real_dirs(path, home):
    """Create only directories beneath home; refuse symlink components."""
    home = Path(home).resolve(strict=True)
    for part in path.relative_to(home).parts:
        home = home / part
        home.mkdir(mode=0o700, exist_ok=True)
        if not stat.S_ISDIR(home.lstat().st_mode):
            raise ValueError("Registration directory is not a real directory")


def check_dirs(path, home):
    home = Path(home).resolve(strict=True)
    for part in path.relative_to(home).parts:
        home = home / part
        if not stat.S_ISDIR(home.lstat().st_mode):
            raise ValueError("Registration directory is not a real directory")


def write_new(path, content, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def manifest_bytes(launcher, extension_id, description=DESCRIPTION):
    return (json.dumps({"name": HOST_NAME, "description": description,
                        "path": str(launcher), "type": "stdio",
                        "allowed_origins": [expected_origin(extension_id)]},
                       indent=2) + "\n").encode("utf-8")


def regular(path):
    return stat.S_ISREG(path.lstat().st_mode)


def install(home, extension_id, python=None, source=None):
    expected_origin(extension_id)
    manifest, private = paths(home)
    python = Path(python or sys.executable).resolve(strict=True)
    source = Path(source or Path(__file__).with_name("native_host.py")).resolve(strict=True)
    if not regular(python) or not os.access(python, os.X_OK) or not regular(source):
        raise ValueError("Invalid Python interpreter or host source")
    if manifest.exists() or manifest.is_symlink() or private.exists() or private.is_symlink():
        raise FileExistsError("Existing host registration or directory; refusing overwrite")
    real_dirs(manifest.parent, home)
    real_dirs(private.parent, home)
    private.mkdir(mode=0o700)
    launcher = private / "launch"
    script = private / "native_host.py"
    created = []
    try:
        write_new(script, source.read_bytes())
        created.append(script)
        # All dynamic arguments are shell-quoted; no request data enters a shell.
        command = "exec " + " ".join(shlex.quote(str(arg)) for arg in
                    (python, "-I", script, "--extension-id", extension_id))
        write_new(launcher, ("#!/bin/sh\n" + command + ' "$@"\n').encode("utf-8"), 0o700)
        created.append(launcher)
        write_new(manifest, manifest_bytes(launcher, extension_id))
    except BaseException:
        for file in reversed(created):
            file.unlink(missing_ok=True)
        private.rmdir()
        raise
    return manifest


def uninstall(home, extension_id):
    manifest, private = paths(home)
    check_dirs(manifest.parent, home)
    check_dirs(private, home)
    launcher, script = private / "launch", private / "native_host.py"
    # Permit only the exact current or known historical registration. All
    # other fields, serialization, path, origin and directory checks stay strict.
    allowed = {manifest_bytes(launcher, extension_id, description)
               for description in (DESCRIPTION, LEGACY_DESCRIPTION)}
    if (not regular(manifest) or manifest.stat().st_size > 16384
            or manifest.read_bytes() not in allowed):
        raise ValueError("Registration differs from expected; refusing removal")
    if set(private.iterdir()) != {launcher, script} or not all(
            regular(p) for p in (launcher, script)):
        raise ValueError("Unexpected host files; refusing removal")
    # Disable browser launch first. Never remove a shared Chrome directory.
    manifest.unlink()
    launcher.unlink()
    script.unlink()
    private.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("--extension-id", required=True)
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.exit(2, "This registration tool currently supports macOS only.\n")
    try:
        if args.action == "install":
            install(Path.home(), args.extension_id)
            print("Native host registered for this Chrome extension.")
        else:
            uninstall(Path.home(), args.extension_id)
            print("Native host unregistered.")
    except (OSError, ValueError):
        parser.exit(2, "Registration operation refused or failed; inspect existing files before retrying.\n")


if __name__ == "__main__":
    main()
