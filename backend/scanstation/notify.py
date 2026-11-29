"""Windows toast notifications (with sound) when a scan finishes or fails.

Uses Windows PowerShell's built-in WinRT toast support, so nothing extra is
installed. Clicking the notification opens the scan in the browser.
Turn off with the environment variable SCANSTATION_NOTIFY=0.
Windows "Do not disturb" / Focus mode can hide or silence them.
"""
import base64
import os
import subprocess
from xml.sax.saxutils import escape

CREATE_NO_WINDOW = 0x08000000
# Windows PowerShell's own app id: registered on every Windows 10/11 install.
APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
SOUNDS = {"ok": "ms-winsoundevent:Notification.Default",
          "fail": "ms-winsoundevent:Notification.Reminder"}

_SCRIPT = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml(@'
__XML__
'@)
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('__APPID__').Show($toast)
"""


def enabled() -> bool:
    return os.environ.get("SCANSTATION_NOTIFY", "1") != "0"


def toast(title: str, message: str, url: str | None = None, kind: str = "ok",
          wait: bool = False) -> int | None:
    """Show a toast. Returns PowerShell's exit code if wait=True, else None."""
    launch = f' activationType="protocol" launch="{escape(url)}"' if url else ""
    xml = (f'<toast{launch}><visual><binding template="ToastGeneric">'
           f"<text>{escape(title)}</text><text>{escape(message)}</text>"
           f'</binding></visual><audio src="{SOUNDS.get(kind, SOUNDS["ok"])}"/></toast>')
    script = _SCRIPT.replace("__XML__", xml).replace("__APPID__", APP_ID)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    if wait:
        r = subprocess.run(cmd, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or f"powershell exit {r.returncode}")
        return r.returncode
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=CREATE_NO_WINDOW)
    return None
