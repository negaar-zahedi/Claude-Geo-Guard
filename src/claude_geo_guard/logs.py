"""A portable monitor log so every platform can show what the guard decided."""

import datetime
import json
import logging
import re
import time
from logging.handlers import RotatingFileHandler

MAX_BYTES = 1_000_000
BACKUPS = 3


def path(paths):
    return paths.manifest.parent / "monitor.log"


def configure(paths):
    logger = logging.getLogger("claude-geo-guard")
    target = path(paths)
    for existing in list(logger.handlers):
        name = str(getattr(existing, "baseFilename", ""))
        if name.endswith("monitor.log"):
            logger.removeHandler(existing)
            existing.close()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            target, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8"
        )
    except OSError:
        # A log file is a convenience; monitoring must still run without it.
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%dT%H:%M:%S"))
    logger.addHandler(handler)
    if logger.level > logging.INFO or logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)


def _open(paths):
    try:
        return path(paths).read_text(errors="replace").splitlines()
    except OSError:
        return []


def since_prefix(value):
    """A comparable timestamp prefix, or None for an unparseable start time."""
    text = (value or "").strip().lower()
    if not text:
        return None
    if text == "today":
        return datetime.date.today().isoformat()
    match = re.fullmatch(r"(\d+)\s+(minute|hour|day)s?\s+ago", text)
    if match:
        delta = datetime.timedelta(**{match[2] + "s": int(match[1])})
        return (datetime.datetime.now() - delta).strftime("%Y-%m-%dT%H:%M:%S")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}([t ]\d{2}:\d{2}(:\d{2})?)?", text):
        return text.replace(" ", "T")
    raise ValueError(
        f"cannot understand --since {value!r}; use today, ISO time or '10 minutes ago'"
    )


def entries(paths, lines=100, since=None):
    prefix = since_prefix(since)
    records = []
    for line in _open(paths):
        stamp, _space, body = line.partition(" ")
        if prefix is not None and stamp < prefix:
            continue
        try:
            data = json.loads(body)
        except ValueError:
            data = {"message": body or line}
        if isinstance(data, dict):
            records.append({"time": stamp, **data})
    return records[-lines:] if lines > 0 else []


def text(paths, lines=100, since=None):
    output = []
    for record in entries(paths, lines, since):
        stamp, body = record.pop("time", ""), record.pop("message", None)
        if body is None:
            body = json.dumps(record, ensure_ascii=False)
        output.append(f"{stamp} {body}".strip())
    return "\n".join(output)


def follow(paths, lines=100, stop=None, stream=None, interval=0.5):
    """Print new entries until cancelled; no inotify, so a plain bounded poll."""
    import sys

    stream = stream or sys.stdout
    seen = 0
    current = _open(paths)
    for line in current[-lines:]:
        print(line, file=stream, flush=True)
    seen = len(current)
    while not (stop and stop.is_set()):
        time.sleep(interval)
        current = _open(paths)
        if len(current) < seen:
            seen = 0
        for line in current[seen:]:
            print(line, file=stream, flush=True)
        seen = len(current)
