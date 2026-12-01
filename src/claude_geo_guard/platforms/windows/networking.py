"""Route, address and proxy discovery without sending probe packets."""

import ipaddress
import json
import subprocess
from dataclasses import dataclass

from .. import Unroutable
from .environment import powershell

QUERY = r"""
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$ProgressPreference = 'SilentlyContinue'
# Missing IPv6 support must not abort the IPv4 answer.
$routes = @(Get-NetRoute -AddressFamily IPv4,IPv6 -ErrorAction SilentlyContinue |
    Select-Object AddressFamily, DestinationPrefix, NextHop, InterfaceIndex, RouteMetric)
$addresses = @(Get-NetIPAddress -ErrorAction SilentlyContinue |
    Select-Object AddressFamily, InterfaceIndex, IPAddress, PrefixLength, AddressState)
$adapters = @(Get-NetAdapter -ErrorAction SilentlyContinue |
    Select-Object InterfaceIndex, InterfaceDescription, Status, Virtual)
[pscustomobject]@{
    routes = $routes
    addresses = $addresses
    adapters = $adapters
} | ConvertTo-Json -Depth 5 -Compress
"""


@dataclass(frozen=True)
class NetworkState:
    families: tuple[int, ...]
    fingerprint: str


def _proxy():
    """A configured system proxy hides the real route, exactly as on macOS."""
    import winreg

    path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    values = {}
    for root, label in (
        (winreg.HKEY_CURRENT_USER, "user"),
        (winreg.HKEY_LOCAL_MACHINE, "machine"),
    ):
        try:
            with winreg.OpenKey(root, path) as key:
                for name in ("ProxyEnable", "ProxyServer", "AutoConfigURL"):
                    try:
                        values[label + name] = winreg.QueryValueEx(key, name)[0]
                    except OSError:
                        pass
        except OSError:
            pass
    if values.get("userProxyEnable") or values.get("machineProxyEnable"):
        raise ValueError("ambiguous system proxy")
    if values.get("userAutoConfigURL") or values.get("machineAutoConfigURL"):
        raise ValueError("ambiguous system proxy")
    return values


def _command():
    executable = powershell()
    if executable is None:
        raise RuntimeError("PowerShell is unavailable")
    return [executable, "-NoProfile", "-NonInteractive", "-Command", QUERY]


def _query():
    result = subprocess.run(
        _command(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=8,
        check=True,
        stdin=subprocess.DEVNULL,
    )
    try:
        data = json.loads(result.stdout.lstrip("\ufeff"))
    except ValueError:
        raise RuntimeError("could not read the Windows routing table") from None
    if not isinstance(data, dict):
        raise RuntimeError("could not read the Windows routing table")
    return data


def _family(value):
    """Get-NetRoute serializes AddressFamily as 2/23 or IPv4/IPv6 depending on host."""
    text = str(value).strip().lower()
    return {"2": 4, "23": 6, "ipv4": 4, "ipv6": 6}.get(text)


def _loopback(addresses):
    found = set()
    for address in addresses:
        raw = str(address.get("IPAddress", "")).split("%")[0]
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError:
            continue
        if ip.is_loopback:
            found.add(address.get("InterfaceIndex"))
    return found


def snapshot() -> NetworkState:
    proxy = _proxy()
    data = _query()
    routes = [
        {**r, "family": _family(r.get("AddressFamily"))}
        for r in data.get("routes") or []
        if isinstance(r, dict)
    ]
    routes = [r for r in routes if r["family"]]
    addresses = [
        {**a, "family": _family(a.get("AddressFamily"))}
        for a in data.get("addresses") or []
        if isinstance(a, dict)
    ]
    adapters = [a for a in data.get("adapters") or [] if isinstance(a, dict)]
    down = {a.get("InterfaceIndex") for a in adapters if a.get("Status") != "Up"}
    loopback = _loopback(addresses)
    defaults = {}
    for route in routes:
        family = route["family"]
        prefix = str(route.get("DestinationPrefix", ""))
        if (family, prefix) in {(4, "0.0.0.0/0"), (6, "::/0")}:
            index = route.get("InterfaceIndex")
            if index in down or index in loopback:
                continue
            defaults.setdefault(family, []).append(route)
    if not defaults:
        # No default route at all: this is a kill switch, not a filtering failure.
        raise Unroutable("public routes are blocked")
    families = tuple(sorted(defaults))
    default_indexes = {
        route.get("InterfaceIndex") for group in defaults.values() for route in group
    }
    stable = {
        "proxy": proxy,
        "routes": sorted(
            (
                route["family"],
                route.get("DestinationPrefix"),
                route.get("NextHop"),
                route.get("InterfaceIndex"),
                route.get("RouteMetric"),
            )
            for route in routes
            if route["family"] in families
        ),
        "addresses": sorted(
            (
                address["family"],
                address.get("InterfaceIndex"),
                address.get("IPAddress"),
                address.get("PrefixLength"),
                address.get("AddressState"),
            )
            for address in addresses
            if address["family"] in families
        ),
        "adapters": sorted(
            (adapter.get("InterfaceIndex"), adapter.get("Status"))
            for adapter in adapters
            if adapter.get("InterfaceIndex") in default_indexes
        ),
    }
    return NetworkState(families, json.dumps(stable, sort_keys=True))
