"""Windows has no unprivileged per-application cgroup; launches stay in the user tree."""


def command(argv):
    return argv


def scope(pid):
    return None


def members(path):
    return []


def freeze(path, frozen=True, timeout=1.0):
    return False


def kill(path, timeout=2.0):
    return []
