"""Build a native local distributable and verify its frozen runtime."""
import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from app_icon import write_assets, verify_macos_icon
from version_info import write_build_info
from update_stage import stage_package, executable_path
from macos_package import stage_verified_macos, verify_native_bundle
from update_prepare import copy_application

ROOT = Path(__file__).resolve().parent

def target():
    os_name = {"darwin": "macos", "win32": "windows", "linux": "linux"}.get(sys.platform)
    arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64",
            "arm64": "arm64"}.get(platform.machine().lower())
    if not os_name or not arch:
        raise RuntimeError("Unsupported build platform")
    return f"{os_name}-{arch}"

def build(expected):
    actual = target()
    if expected != actual:
        raise RuntimeError(f"Expected {expected}, running on {actual}")
    dist = ROOT / "dist"
    out = ROOT / "packages"
    out.mkdir(exist_ok=True)
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
            "--onedir", "--name", "CI-AutoPilot", "--collect-data", "certifi"]
    metadata = write_build_info(ROOT, actual)
    args.extend(["--add-data", str(metadata.relative_to(ROOT)) + ":."])
    icon = write_assets(ROOT / "build" / "icons", sys.platform)
    if sys.platform in ("darwin", "win32"):
        args.extend(["--windowed", "--icon", str(icon)])
    if sys.platform == "win32":
        args.extend(["--hidden-import", "pystray._win32"])
    elif sys.platform.startswith("linux"):
        args.extend(["--hidden-import", "pystray._xorg"])
    if sys.platform == "darwin":
        args.extend(["--osx-bundle-identifier", "io.github.jason22432150.ciautopilot",
                     "--hidden-import", "AppKit", "--hidden-import", "Foundation",
                     "--hidden-import", "objc"])
    subprocess.run(args + ["desktop.py"], cwd=ROOT, check=True)
    directory = dist / "CI-AutoPilot"
    if sys.platform == "darwin":
        directory = dist / "CI-AutoPilot.app"
        executable = directory / "Contents" / "MacOS" / "CI-AutoPilot"
    elif sys.platform == "win32":
        executable = directory / "CI-AutoPilot.exe"
    else:
        executable = directory / "CI-AutoPilot"
    subprocess.run([str(executable), "--self-test"], check=True, timeout=60)
    expected_commit = json.loads(metadata.read_text(encoding="utf-8"))["commit"]
    if expected_commit:
        subprocess.run([str(executable), "--verify-build", expected_commit], check=True, timeout=60)
        # Verify the independent updater mode from a complete copied app,
        # not from the running installation. No live install in CI here.
        with tempfile.TemporaryDirectory(prefix="ci-autopilot-helper-smoke-") as temp:
            copied = Path(temp) / directory.name
            copy_application(directory, copied, actual)
            subprocess.run([str(executable_path(copied, actual)), "--updater-self-test",
                            expected_commit], check=True, timeout=60)
    subprocess.run([str(executable), "--tls-self-test"], check=True, timeout=45)
    if sys.platform == "darwin":
        import plistlib
        with (directory / "Contents" / "Info.plist").open("rb") as handle:
            metadata = plistlib.load(handle)
        icon_name = metadata["CFBundleIconFile"]
        bundled_icon = directory / "Contents" / "Resources" / icon_name
        if not bundled_icon.is_file() or bundled_icon.read_bytes() != icon.read_bytes():
            raise RuntimeError("Missing or mismatched macOS bundle icon")
        verify_macos_icon(bundled_icon)
    elif sys.platform.startswith("linux"):
        shutil.copyfile(icon, directory / "ci-autopilot.png")
    stem = out / f"CI-AutoPilot-{actual}"
    if sys.platform == "darwin":
        archive = stem.with_suffix(".zip")
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                        str(directory), str(archive)], check=True)
    elif sys.platform == "win32":
        archive = Path(shutil.make_archive(str(stem), "zip", dist, directory.name))
    else:
        archive = stem.with_suffix(".tar.gz")
        with tarfile.open(archive, "w:gz") as handle:
            handle.add(directory, arcname=directory.name)
    # Test the actual distributed package, not only PyInstaller's dist tree.
    with tempfile.TemporaryDirectory(prefix="ci-autopilot-stage-smoke-") as temp:
        staged = stage_package(archive, temp, actual)
        staged_exe = executable_path(staged, actual)
        command = [str(staged_exe), "--verify-build", expected_commit] if expected_commit else [str(staged_exe), "--self-test"]
        subprocess.run(command, check=True, timeout=60)
    if sys.platform == "darwin":
        # This archive was produced locally above and passed bounded extraction.
        # Use native ditto only on the CI-generated package, never user input.
        with tempfile.TemporaryDirectory(prefix="ci-autopilot-native-smoke-") as temp:
            restored = stage_verified_macos(archive, temp, actual)
            verify_native_bundle(directory, restored)
            restored_exe = executable_path(restored, actual)
            command = [str(restored_exe), "--verify-build", expected_commit] if expected_commit else [str(restored_exe), "--self-test"]
            subprocess.run(command, check=True, timeout=60)
    with archive.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    archive.with_name(archive.name + ".sha256").write_text(
        f"{digest}  {archive.name}\n", encoding="ascii")
    print(archive)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default=target())
    build(parser.parse_args().target)
