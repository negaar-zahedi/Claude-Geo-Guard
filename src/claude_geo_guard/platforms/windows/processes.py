"""Same-user process evidence through Win32: exact paths, never process names.

Every handle is opened, revalidated and only then acted on. Suspension uses
NtSuspendProcess, the same primitive Task Manager uses for "Suspend".
"""

import ctypes
import ipaddress
import os
import socket
import struct
import sys
import time
from ctypes import wintypes as w
from dataclasses import dataclass
from functools import lru_cache

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_VM_READ = 0x0010
PROCESS_TERMINATE = 0x0001
PROCESS_SUSPEND_RESUME = 0x0800
TOKEN_QUERY = 0x0008
ERROR_INSUFFICIENT_BUFFER = 122
AF_INET = 2
AF_INET6 = 23
TCP_TABLE_OWNER_PID_ALL = 5
CONNECTED_STATES = {3, 4, 5}  # SYN_RCVD, SYN_SENT, ESTABLISHED


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", w.DWORD),
        ("cntUsage", w.DWORD),
        ("th32ProcessID", w.DWORD),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", w.DWORD),
        ("cntThreads", w.DWORD),
        ("th32ParentProcessID", w.DWORD),
        ("pcPriClassBase", w.LONG),
        ("dwFlags", w.DWORD),
        ("szExeFile", w.WCHAR * 260),
    ]


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", w.DWORD)]


class TOKEN_USER(ctypes.Structure):
    _fields_ = [("User", SID_AND_ATTRIBUTES)]


class PROCESS_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Reserved1", ctypes.c_void_p),
        ("PebBaseAddress", ctypes.c_void_p),
        ("Reserved2", ctypes.c_void_p * 2),
        ("UniqueProcessId", ctypes.c_void_p),
        ("Reserved3", ctypes.c_void_p),
    ]


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", w.USHORT),
        ("MaximumLength", w.USHORT),
        ("Buffer", ctypes.c_void_p),
    ]


class TCPROW(ctypes.Structure):
    _fields_ = [
        ("dwState", w.DWORD),
        ("dwLocalAddr", w.DWORD),
        ("dwLocalPort", w.DWORD),
        ("dwRemoteAddr", w.DWORD),
        ("dwRemotePort", w.DWORD),
        ("dwOwningPid", w.DWORD),
    ]


class TCP6ROW(ctypes.Structure):
    _fields_ = [
        ("ucLocalAddr", w.BYTE * 16),
        ("dwLocalScopeId", w.DWORD),
        ("dwLocalPort", w.DWORD),
        ("ucRemoteAddr", w.BYTE * 16),
        ("dwRemoteScopeId", w.DWORD),
        ("dwRemotePort", w.DWORD),
        ("dwState", w.DWORD),
        ("dwOwningPid", w.DWORD),
    ]


@dataclass(frozen=True)
class Process:
    pid: int
    start: int
    parent: int
    executable: str
    tty: int = 0


@lru_cache
def _api():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")
    iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)
    kernel32.OpenProcess.restype = w.HANDLE
    kernel32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel32.CloseHandle.argtypes = [w.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        w.HANDLE,
        w.DWORD,
        w.LPWSTR,
        ctypes.POINTER(w.DWORD),
    ]
    times = ctypes.POINTER(w.FILETIME)
    kernel32.GetProcessTimes.argtypes = [w.HANDLE, times, times, times, times]
    kernel32.CreateToolhelp32Snapshot.restype = w.HANDLE
    kernel32.Process32FirstW.argtypes = [w.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.ReadProcessMemory.argtypes = [
        w.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    kernel32.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
    advapi32.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    advapi32.GetTokenInformation.argtypes = [
        w.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        w.DWORD,
        ctypes.POINTER(w.DWORD),
    ]
    advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
    kernel32.LocalFree.argtypes = [w.HLOCAL]
    kernel32.LocalFree.restype = w.HLOCAL
    iphlpapi.GetExtendedTcpTable.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(w.DWORD),
        w.BOOL,
        w.DWORD,
        ctypes.c_int,
        w.DWORD,
    ]
    iphlpapi.GetExtendedTcpTable.restype = w.DWORD
    ntdll.NtQueryInformationProcess.argtypes = [
        w.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        w.ULONG,
        ctypes.POINTER(w.ULONG),
    ]
    ntdll.NtSuspendProcess.argtypes = [w.HANDLE]
    ntdll.NtResumeProcess.argtypes = [w.HANDLE]
    return kernel32, advapi32, ntdll, iphlpapi


def _close(handle):
    if handle:
        _api()[0].CloseHandle(handle)


def _open(pid, access):
    handle = _api()[0].OpenProcess(access, False, pid)
    if not handle:
        raise OSError(ctypes.get_last_error(), f"cannot open process {pid}")
    return handle


def _path(handle):
    size = w.DWORD(32768)
    buffer = ctypes.create_unicode_buffer(size.value)
    if not _api()[0].QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
        raise OSError(ctypes.get_last_error(), "cannot read the process path")
    return buffer.value


def _start(handle):
    creation, exit_, kernel, user = (w.FILETIME() for _ in range(4))
    if not _api()[0].GetProcessTimes(handle, *map(ctypes.byref, (creation, exit_, kernel, user))):
        raise OSError(ctypes.get_last_error(), "cannot read the process start time")
    return (creation.dwHighDateTime << 32) | creation.dwLowDateTime


def _parent(handle):
    info = PROCESS_BASIC_INFORMATION()
    returned = w.ULONG()
    status = _api()[2].NtQueryInformationProcess(
        handle, 0, ctypes.byref(info), ctypes.sizeof(info), ctypes.byref(returned)
    )
    return int(info.Reserved3 or 0) if status == 0 and info.Reserved3 else 0


def _sid(handle):
    token = w.HANDLE()
    if not _api()[1].OpenProcessToken(handle, TOKEN_QUERY, ctypes.byref(token)):
        return None
    try:
        size = w.DWORD()
        _api()[1].GetTokenInformation(token, 1, None, 0, ctypes.byref(size))
        if not size.value:
            return None
        data = ctypes.create_string_buffer(size.value)
        if not _api()[1].GetTokenInformation(token, 1, data, size, ctypes.byref(size)):
            return None
        user = ctypes.cast(data, ctypes.POINTER(TOKEN_USER)).contents
        text = w.LPWSTR()
        if not _api()[1].ConvertSidToStringSidW(user.User.Sid, ctypes.byref(text)):
            return None
        try:
            return text.value
        finally:
            _api()[0].LocalFree(ctypes.cast(text, ctypes.c_void_p))
    finally:
        _close(token)


@lru_cache
def _self_sid():
    handle = _api()[0].GetCurrentProcess()
    return _sid(handle)


def inspect(pid, check_user=True):
    if pid <= 0:
        return None
    try:
        handle = _open(pid, PROCESS_QUERY_LIMITED_INFORMATION)
    except OSError:
        return None
    try:
        if check_user and _sid(handle) != _self_sid():
            return None
        return Process(pid, _start(handle), _parent(handle), _path(handle))
    except OSError:
        return None
    finally:
        _close(handle)


def _snapshot():
    api = _api()[0]
    snapshot = api.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot in (None, w.HANDLE(-1).value):
        raise OSError("could not enumerate processes")
    entries = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        more = api.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            entries.append(
                (entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile.lower())
            )
            more = api.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        _close(snapshot)
    return entries


def _key(path):
    # Accept both separators and case differences; the tests also run the adapter off Windows.
    return os.path.normcase(str(path).replace("\\", "/"))


def _names(binaries):
    # Split before normcase: Windows normcase turns "/" back into "\",
    # which would leave the whole path in this set.
    return {str(path).replace("\\", "/").rsplit("/", 1)[-1].lower() for path in binaries}


def scan(binaries, previous=()):
    binaries = {str(path) for path in binaries}
    wanted = _names(binaries)
    keys = {_key(path) for path in binaries}
    if not wanted:
        return []
    entries = _snapshot()
    known = {(p.pid, p.start) for p in previous}
    candidates = {pid for pid, _parent, name in entries if name in wanted}
    candidates |= {p.pid for p in previous}
    selected = {}
    for pid in candidates:
        if pid == os.getpid():
            continue
        process = inspect(pid)
        if process is None:
            continue
        if _key(process.executable) in keys or (process.pid, process.start) in known:
            selected[pid] = process
    parents = {pid: parent for pid, parent, _name in entries}
    while True:
        fresh = {}
        for pid, parent, _name in entries:
            if pid not in selected and parent in selected and pid != os.getpid():
                process = inspect(pid, check_user=False)
                if process is not None and process.start >= selected[parent].start:
                    fresh[pid] = process
        if not fresh:
            break
        selected.update(fresh)
    # Retain previously identified helpers whose parent has already exited.
    for process in previous:
        if process.pid not in selected and process.pid in parents:
            current = inspect(process.pid, check_user=False)
            if current is not None and current.start == process.start:
                selected[process.pid] = current
    return list(selected.values())


def expand(processes):
    return list({(p.pid, p.start): p for p in processes}.values())


def _read(handle, address, buffer, size):
    read = ctypes.c_size_t()
    ok = _api()[0].ReadProcessMemory(
        handle, ctypes.c_void_p(address), buffer, size, ctypes.byref(read)
    )
    return bool(ok) and read.value == size


def _pointer(handle, address):
    raw = ctypes.c_void_p()
    if not _read(handle, address, ctypes.byref(raw), ctypes.sizeof(raw)):
        return 0
    return int(raw.value or 0)


def _command_line(pid):
    """None when the command line cannot be read: callers must then fail closed."""
    try:
        handle = _open(pid, PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ)
    except OSError:
        return None
    try:
        info = PROCESS_BASIC_INFORMATION()
        returned = w.ULONG()
        if (
            _api()[2].NtQueryInformationProcess(
                handle, 0, ctypes.byref(info), ctypes.sizeof(info), ctypes.byref(returned)
            )
            != 0
            or not info.PebBaseAddress
        ):
            return None
        wide = sys.maxsize > 2**32
        parameters = _pointer(handle, int(info.PebBaseAddress) + (0x20 if wide else 0x10))
        if not parameters:
            return None
        text = UNICODE_STRING()
        if not _read(
            handle,
            parameters + (0x70 if wide else 0x40),
            ctypes.byref(text),
            ctypes.sizeof(text),
        ):
            return None
        if not 0 < text.Length <= 32768:
            return []
        buffer = ctypes.create_unicode_buffer(text.Length // 2 + 1)
        if not _read(handle, int(text.Buffer), buffer, text.Length):
            return None
        return buffer.value.split()
    finally:
        _close(handle)


@lru_cache(maxsize=256)
def _kind(pid, start):
    """Classify a Chromium helper once. Unknown arguments mean "pause it"."""
    command = _command_line(pid)
    if command is None:
        return "other"
    arguments = dict(
        argument[2:].split("=", 1)
        for argument in command
        if argument.startswith("--") and "=" in argument
    )
    kind = arguments.get("type")
    if kind == "utility":
        return "network" if "NetworkService" in arguments.get("utility-sub-type", "") else "other"
    return "window" if kind in {None, "renderer", "gpu-process", "zygote"} else "other"


def interface(process, binaries):
    """Draws or serves the window: see platforms/linux/processes.py."""
    if _key(process.executable) not in {_key(path) for path in binaries}:
        return False
    try:
        return _kind(process.pid, process.start) == "window"
    except (OSError, ValueError):
        return False


def _suspend(process):
    try:
        handle = _open(process.pid, PROCESS_SUSPEND_RESUME)
    except OSError:
        return False
    try:
        current = inspect(process.pid, check_user=False)
        if current is None or (current.start, current.executable) != (
            process.start,
            process.executable,
        ):
            return False
        return _api()[2].NtSuspendProcess(handle) == 0
    finally:
        _close(handle)


def _resume(process):
    try:
        handle = _open(process.pid, PROCESS_SUSPEND_RESUME)
    except OSError:
        return False
    try:
        current = inspect(process.pid, check_user=False)
        if current is None or (current.start, current.executable) != (
            process.start,
            process.executable,
        ):
            return False
        return _api()[2].NtResumeProcess(handle) == 0
    finally:
        _close(handle)


def pause(processes, binaries=frozenset()):
    return [p for p in expand(processes) if not interface(p, binaries) and _suspend(p)]


def resume(processes):
    for process in processes:
        _resume(process)


def _kill(process):
    try:
        handle = _open(process.pid, PROCESS_TERMINATE)
    except OSError:
        return False
    try:
        current = inspect(process.pid, check_user=False)
        if current is None or (current.start, current.executable) != (
            process.start,
            process.executable,
        ):
            return False
        return bool(_api()[0].TerminateProcess(handle, 1))
    finally:
        _close(handle)


def _alive(process):
    current = inspect(process.pid, check_user=False)
    return current is not None and current.start == process.start


def halt(processes, timeout=2.0):
    targets = expand(processes)
    for process in targets:
        _suspend(process)
    for process in targets:
        _kill(process)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        targets = [p for p in targets if _alive(p)]
        if not targets:
            break
        time.sleep(0.02)
    return targets


def terminate(processes, grace=5, stop=None):
    for process in processes:
        _resume(process)
        _kill(process)
    deadline = time.monotonic() + grace
    remaining = list(processes)
    while remaining and time.monotonic() < deadline:
        remaining = [p for p in remaining if _alive(p)]
        if stop is not None and stop.wait(0.1):
            break
        if stop is None:
            time.sleep(0.1)
    for process in remaining:
        _kill(process)


def _public(ip):
    mapped = getattr(ip, "ipv4_mapped", None)
    ip = mapped or ip
    return not (ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_link_local)


def _public_v4(value):
    try:
        return _public(ipaddress.ip_address(socket.inet_ntoa(struct.pack("<L", value))))
    except (OSError, ValueError):
        return False


def _public_v6(raw):
    try:
        return _public(ipaddress.ip_address(socket.inet_ntop(AF_INET6, raw)))
    except (OSError, ValueError):
        return False


def _table(family, row_type):
    api = _api()[3]
    size = w.DWORD()
    api.GetExtendedTcpTable(None, ctypes.byref(size), False, family, TCP_TABLE_OWNER_PID_ALL, 0)
    if size.value == 0:
        return []
    buffer = ctypes.create_string_buffer(size.value)
    if (
        api.GetExtendedTcpTable(
            buffer, ctypes.byref(size), False, family, TCP_TABLE_OWNER_PID_ALL, 0
        )
        != 0
    ):
        return []
    count = ctypes.cast(buffer, ctypes.POINTER(w.DWORD)).contents.value
    offset = ctypes.sizeof(w.DWORD)
    rows = []
    for _ in range(count):
        rows.append(row_type.from_buffer(buffer, offset))
        offset += ctypes.sizeof(row_type)
    return rows


def connected(processes):
    """Processes holding a TCP connection to a non-local address."""
    owners = {process.pid for process in processes}
    if not owners:
        return []
    found = []
    for row in _table(AF_INET, TCPROW):
        if (
            row.dwOwningPid in owners
            and row.dwState in CONNECTED_STATES
            and _public_v4(row.dwRemoteAddr)
        ):
            found.append(row.dwOwningPid)
    for row in _table(AF_INET6, TCP6ROW):
        if (
            row.dwOwningPid in owners
            and row.dwState in CONNECTED_STATES
            and _public_v6(bytes(row.ucRemoteAddr))
        ):
            found.append(row.dwOwningPid)
    return [p for p in processes if p.pid in found]
