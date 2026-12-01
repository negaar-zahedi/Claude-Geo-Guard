"""Reject local overrides for first-party Claude domains before contacting them."""

import os
import sys
from pathlib import Path

DOMAINS = ("claude.ai", "claude.com", "anthropic.com")


def hosts_path():
    if sys.platform == "win32":
        return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/drivers/etc/hosts"
    return Path("/etc/hosts")


def check_hosts(path=None):
    path = hosts_path() if path is None else path
    for line in path.read_bytes().splitlines():
        fields = line.partition(b"#")[0].split()
        for alias in fields[1:]:
            name = alias.lower().rstrip(b".")
            for domain in DOMAINS:
                suffix = domain.encode("ascii")
                if name == suffix or name.endswith(b"." + suffix):
                    raise ValueError(f"protected domain overridden in {path}")
