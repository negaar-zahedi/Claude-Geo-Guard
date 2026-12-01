"""Native Windows messages. Presentation never changes the access decision."""

import ctypes
import subprocess
from xml.sax.saxutils import escape

MB_OK = 0x00000000
MB_ICONERROR = 0x00000010
MB_ICONWARNING = 0x00000030
MB_SETFOREGROUND = 0x00010000
MB_TOPMOST = 0x00040000
TITLE = "Claude Guard"


def egress_lines(verdict):
    families = sorted(verdict.countries.keys() | verdict.ips.keys() | verdict.errors.keys())
    if not families:
        return ["Detected country / IP: Not verified - IP not returned"]
    return [
        (
            f"Detected IPv{family}: "
            f"{verdict.countries.get(family, 'Not verified')} - "
            f"{verdict.ips.get(family, 'IP not returned')}"
        )
        for family in families
    ]


def describe(error, *, runtime=False):
    heading = "Claude Desktop could not open"
    explanation = "The guard could not complete its launch checks."
    next_step = "Check your connection, then open Claude again."
    facts = []
    verdict = getattr(error, "verdict", None)
    if verdict is not None:
        heading = (
            "Claude was closed by the guard" if runtime else "Could not verify your connection"
        )
        explanation = (
            "The guard could not verify the connection, so Claude was closed."
            if runtime
            else "The guard could not verify the connection, so Claude stayed closed."
        )
        if verdict.reason.startswith("egress outside configured country "):
            explanation = "The connection does not match the allowed country, so Claude " + (
                "was closed." if runtime else "stayed closed."
            )
            next_step = "Use a connection in the allowed country, then open Claude again."
        elif "does not match configured allowed_ips" in verdict.reason:
            explanation = "The public IP is not allowed, so Claude " + (
                "was closed." if runtime else "stayed closed."
            )
            next_step = "Check the connection and allowed_ips setting, then open Claude again."
        if verdict.allowed_country:
            facts.append(f"Allowed country: {verdict.allowed_country}")
        facts.extend(egress_lines(verdict))
        facts.append(f"IP filter: {'Enabled' if verdict.allowed_ips else 'Off'}")
    sections = [heading, explanation]
    if facts:
        sections.append("\n".join(facts))
    sections.extend((next_step, f"Technical details: {error}"))
    return "\n\n".join(sections)


def _message_box(text, icon=MB_ICONERROR):
    try:
        ctypes.windll.user32.MessageBoxW(
            None, text, TITLE, MB_OK | icon | MB_SETFOREGROUND | MB_TOPMOST
        )
        return True
    except (AttributeError, OSError):
        return False


def available():
    return "messagebox"


def show_error(error, runtime=False, stop=None):
    return _message_box(describe(error, runtime=runtime))


def show_warning(message):
    _message_box(message, MB_ICONWARNING)


def show_success(verdict):
    lines = [f"Country matches your setting: {verdict.allowed_country}"]
    lines += egress_lines(verdict)
    if verdict.allowed_ips:
        lines.append("Public IP also matches your allowed IPs.")
    notify("\n".join(lines))


def progress_command(message):
    """A topmost, non-interactive window while the check runs; killed when it finishes."""
    message = message.replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$f = New-Object System.Windows.Forms.Form;"
        "$f.Text = 'Claude Guard';$f.Width = 420;$f.Height = 120;"
        "$f.StartPosition = 'CenterScreen';$f.TopMost = $true;"
        "$f.FormBorderStyle = 'FixedDialog';$f.MaximizeBox = $false;"
        "$f.MinimizeBox = $false;$f.ControlBox = $false;"
        "$l = New-Object System.Windows.Forms.Label;"
        f"$l.Text = '{message}';$l.AutoSize = $true;$l.Left = 20;$l.Top = 20;"
        "$f.Controls.Add($l);[void]$f.ShowDialog()"
    )
    return [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-WindowStyle",
        "Hidden",
        "-Command",
        script,
    ]


def notify(message):
    """Best-effort Windows toast; silence is acceptable, blocking the check is not."""
    safe = escape(message).replace("'", "''").replace("\n", " ")
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
        "ContentType = WindowsRuntime] > $null;"
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        '$xml.LoadXml(\'<toast><visual><binding template="ToastGeneric">'
        "<text>Claude Guard</text><text>" + safe + "</text></binding></visual></toast>');"
        "$toast = New-Object Windows.UI.Notifications.ToastNotification $xml;"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
        "'Claude Guard').Show($toast)"
    )
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        pass
