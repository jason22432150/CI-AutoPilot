"""Best-effort desktop notifications, without third-party runtime packages."""
import base64
import json
import os
import shutil
import subprocess
import sys

MAC_SCRIPT = """on run argv
    display notification (item 2 of argv) with title (item 1 of argv)
end run"""

# Fixed program. User-controlled strings are supplied as JSON via stdin, never as code.
WINDOWS_SCRIPT = r"""
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
$data = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$icon = New-Object System.Windows.Forms.NotifyIcon
try {
    $icon.Icon = [System.Drawing.SystemIcons]::Information
    $icon.Visible = $true
    $icon.BalloonTipTitle = [string]$data.title
    $icon.BalloonTipText = [string]$data.body
    $icon.ShowBalloonTip(5000)
    Start-Sleep -Seconds 6
} finally {
    $icon.Dispose()
}
"""

def clean(value, limit):
    return " ".join(str(value).split())[:limit]

def notification_command(title, body, platform=None, which=shutil.which):
    platform = platform or sys.platform
    title, body = clean(title, 60), clean(body, 240)
    if platform == "darwin":
        tool = which("osascript")
        return ([tool, "-e", MAC_SCRIPT, "--", title, body], None) if tool else (None, None)
    if platform.startswith("linux"):
        tool = which("notify-send")
        return ([tool, "--app-name=CI-AutoPilot", "--", title, body], None) if tool else (None, None)
    if platform == "win32":
        tool = which("powershell.exe")
        if tool:
            encoded = base64.b64encode(WINDOWS_SCRIPT.encode("utf-16-le")).decode("ascii")
            return ([tool, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                    json.dumps({"title": title, "body": body}, ensure_ascii=True).encode("ascii"))
    return None, None

def notify(title, body):
    """Return whether the OS helper exited successfully, not whether it displayed a toast."""
    command, payload = notification_command(title, body)
    if not command:
        return False
    try:
        result = subprocess.run(command, input=payload, capture_output=True,
                                timeout=12, check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                if os.name == "nt" else 0)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
