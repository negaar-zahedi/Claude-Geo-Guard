"""Guarded Claude Desktop: the Start Menu shortcut goes through our launcher."""

import os
import subprocess
from pathlib import Path

from ... import config
from ...checker import check
from ...launch_progress import verifying
from ...timezone import launch_environment, launch_timezone_label
from . import dialogs, service
from .environment import literal, run, run_json

LAUNCHER = "claude-geo-guard-desktop.vbs"


def programs():
    roots = [
        Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
        / "Microsoft/Windows/Start Menu/Programs",
    ]
    return [root for root in roots if root.is_dir()]


def destination(paths):
    return paths.bin / LAUNCHER


def _key(path):
    return os.path.normcase(str(path).replace("\\", "/"))


def _resolve(path):
    data = run_json(
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + literal(path) + ");"
        "[pscustomobject]@{target=$s.TargetPath;arguments=$s.Arguments;"
        "working_directory=$s.WorkingDirectory;icon=$s.IconLocation;"
        "description=$s.Description} | ConvertTo-Json -Compress"
    )
    if not isinstance(data, dict) or not data.get("target"):
        raise ValueError(f"shortcut {path} has no target")
    return data


def _valid_signature(executable, signature):
    if str(signature.get("status", "")).lower() != "valid":
        return False
    if "anthropic" in str(signature.get("subject", "")).lower():
        return True
    # Store-signed packages are signed by Microsoft; WindowsApps is administrator-only.
    return "\\windowsapps\\" in str(executable).lower().replace("/", "\\")


def _signature(executable):
    data = run_json(
        "$s = Get-AuthenticodeSignature -LiteralPath " + literal(executable) + ";"
        "[pscustomobject]@{status=[string]$s.Status;"
        "subject=if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { '' }}"
        " | ConvertTo-Json -Compress"
    )
    return data if isinstance(data, dict) else {}


def _record(path, shortcut=None):
    target = str(shortcut["target"]).strip().strip('"') if shortcut else str(path)
    target = str(Path(target))
    if Path(target).suffix.lower() != ".exe" or "claude" not in Path(target).name.lower():
        raise ValueError("unexpected Claude executable name")
    launch = str(Path(target))
    target_path = Path(target)
    if not target_path.is_file():
        raise ValueError(f"Claude executable is missing: {target}")
    executable = str(target_path.resolve())
    info = Path(executable).stat()
    signature = _signature(executable)
    if not _valid_signature(executable, signature):
        raise ValueError("Claude.exe does not have a valid Anthropic signature")
    record = {
        "path": str(path) if shortcut else None,
        "launch": launch,
        "executable": executable,
        "size": info.st_size,
        "modified": info.st_mtime_ns,
        "publisher": signature.get("subject"),
        "shortcut": shortcut,
    }
    if shortcut and str(path).lower().endswith(".lnk"):
        record["path"] = str(path)
    return record


def identify(path):
    candidate = Path(path)
    if candidate.suffix.lower() == ".lnk":
        return _record(candidate, _resolve(candidate))
    return _record(candidate)


def refresh(record):
    """Re-read Claude after an earlier install already pointed the shortcut at us."""
    executable = Path(record["executable"])
    info = executable.stat()
    signature = _signature(str(executable))
    if not _valid_signature(executable, signature):
        raise ValueError("Claude.exe is no longer validly signed by Anthropic")
    return {
        **record,
        "size": info.st_size,
        "modified": info.st_mtime_ns,
        "publisher": signature.get("subject"),
    }


def _shortcuts():
    """Resolve every Start Menu shortcut in one PowerShell run, not one per file."""
    found = []
    for root in programs():
        script = (
            "$shell = New-Object -ComObject WScript.Shell;"
            "@(Get-ChildItem -LiteralPath "
            + literal(root)
            + " -Recurse -Filter *.lnk -ErrorAction SilentlyContinue | ForEach-Object {"
            "$s = $shell.CreateShortcut($_.FullName);"
            "[pscustomobject]@{path=$_.FullName;target=$s.TargetPath;"
            "arguments=$s.Arguments;working_directory=$s.WorkingDirectory;"
            "icon=$s.IconLocation;description=$s.Description}}) | ConvertTo-Json -Depth 4 -Compress"
        )
        try:
            data = run_json(script, timeout=30)
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        for item in data if isinstance(data, list) else [data]:
            if not isinstance(item, dict):
                continue
            target = str(item.get("target", ""))
            name = Path(target).name.lower()
            guarded = name == "wscript.exe" or target.lower().endswith(LAUNCHER.lower())
            if guarded:
                continue
            if "claude" in target.lower() and name.endswith(".exe"):
                found.append((Path(item.get("path", "")), item))
    return found


def discover(paths, explicit):
    if explicit:
        record = identify(explicit)
        if not record.get("path"):
            # An .exe has no shortcut to rewrite; use a matching Start Menu entry.
            wanted = _key(record["executable"])
            for path, data in _shortcuts():
                if _key(data.get("target", "")) == wanted:
                    return _record(path, data)
            raise ValueError(
                "Claude has no Start Menu shortcut to guard; pass its .lnk file or "
                "use --skip-desktop"
            )
        return record
    candidates = []
    for path, data in _shortcuts():
        try:
            candidates.append(_record(path, data))
        except ValueError:
            continue
    for base in (
        os.environ.get("LOCALAPPDATA"),
        os.environ.get("PROGRAMFILES"),
        os.environ.get("PROGRAMFILES(X86)"),
    ):
        if not base:
            continue
        for relative in ("AnthropicClaude/claude.exe", "Programs/Claude/Claude.exe"):
            candidate = Path(base) / relative
            if candidate.is_file():
                candidates.append(_record(candidate))
    unique = {}
    for record in candidates:
        unique.setdefault(os.path.normcase(record["executable"]).lower(), record)
    if not unique:
        raise ValueError(
            "Claude Desktop was not found. Uncheck Claude Desktop to protect only the "
            "terminal, or install Claude Desktop and try again."
        )
    if len(unique) > 1:
        raise ValueError("select one Claude Desktop install with --desktop-app")
    record = list(unique.values())[0]
    if not record.get("path"):
        raise ValueError(
            "Claude Desktop has no Start Menu shortcut to guard. Uncheck Claude Desktop "
            "to protect only the terminal, or create its shortcut first."
        )
    return record


def _create(path, target, arguments, working_directory, icon, description):
    fields = [
        f"$s.TargetPath = {literal(target)}",
        f"$s.Arguments = {literal(arguments or '')}",
        f"$s.WorkingDirectory = {literal(working_directory or '')}",
        f"$s.Description = {literal(description or '')}",
    ]
    if icon:
        fields.append(f"$s.IconLocation = {literal(icon)}")
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut("
        + literal(path)
        + ");"
        + ";".join(fields)
        + ";$s.Save()"
    )
    run(script, timeout=30)


def launcher_contents(paths):
    command = str(paths.bin / "claude-geo-guard.cmd")
    escaped = command.replace('"', '""')
    return (
        'Set shell = CreateObject("WScript.Shell")\r\n'
        f'shell.Run """{escaped}"" desktop", 0, True\r\n'
    ).encode()


def guard(paths, record, write):
    """Point the user's Claude shortcut at the guarded launcher."""
    if not record.get("path"):
        raise ValueError("a Start Menu shortcut is required for guarded launches")
    original = record["shortcut"]
    _create(
        record["path"],
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32/wscript.exe"),
        subprocess.list2cmdline(["//B", "//Nologo", str(destination(paths))]),
        original.get("working_directory")
        or str(Path(record.get("launch", record["executable"])).parent),
        original.get("icon") or f"{record['executable']},0",
        "Claude (guarded by Claude Guard)",
    )


def unguard(record):
    shortcut = record.get("shortcut")
    if not record.get("path") or not shortcut:
        return
    try:
        current = _resolve(record["path"])
    except (OSError, ValueError, subprocess.SubprocessError):
        return
    arguments = str(current.get("arguments", "")).lower()
    if (
        LAUNCHER.lower() not in arguments
        and Path(str(current.get("target", ""))).name.lower() != "wscript.exe"
    ):
        # Someone replaced our shortcut; never overwrite their choice.
        return
    _create(
        record["path"],
        shortcut.get("target", record["executable"]),
        shortcut.get("arguments", ""),
        shortcut.get("working_directory", ""),
        shortcut.get("icon", ""),
        shortcut.get("description", ""),
    )


def _current(record):
    path = Path(record["executable"])
    try:
        info = path.stat()
    except OSError:
        return False
    return (info.st_size, info.st_mtime_ns) == (record["size"], record["modified"])


def launch(paths, args):
    if args:
        raise ValueError("Claude Guard only supports opening the application")
    from ... import installer

    manifest = installer.load_manifest(paths) or {}
    record = manifest.get("windows_app")
    if not record:
        raise ValueError("install Windows Desktop protection first")
    launch = record.get("launch", record["executable"])
    preferences = config.load(paths)
    if not preferences["enabled"]:
        print(config.DISABLED_MESSAGE, flush=True)
        dialogs.show_warning(config.DISABLED_MESSAGE)
        subprocess.Popen([launch], cwd=str(Path(launch).parent), close_fds=True)
        return
    with verifying():
        if not service.healthy(paths):
            raise ValueError("runtime monitor is inactive; run Claude Guard and repair it")
        verdict = check()
        detail = "\n".join(
            f"IPv{family}: {verdict.countries.get(family, 'unavailable')} - "
            f"{verdict.ips.get(family, 'unavailable')}"
            for family in sorted(verdict.countries.keys() | verdict.ips.keys())
        )
        if not verdict.allowed:
            raise ValueError(
                f"{verdict.reason}\nAllowed country: {verdict.allowed_country}\n"
                f"{detail or 'Country and IP unavailable'}"
            )
        if not _current(record):
            raise ValueError("Claude Desktop changed; inspect it and rerun installation")
        environment = launch_environment(paths, preferences=preferences)
    subprocess.Popen(
        [launch],
        cwd=str(Path(launch).parent),
        env=environment,
        close_fds=True,
    )
    if preferences["success_notifications"]:
        dialogs.notify(f"{detail}\nTimezone for new launches: {launch_timezone_label(preferences)}")
