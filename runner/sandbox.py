# Sandbox prelude for Python jobs: runs before the learner's code, in the same process.
#
# Python has no permission model like Node's --permission, so this installs an audit hook
# (PEP 578). Audit hooks can't be removed once added. It refuses:
#   - opening files for writing, and reading anything outside the Python installation
#     (the standard library stays importable; the job's own script was read before this);
#   - subprocesses, exec, fork, signals to other processes;
#   - sockets;
#   - ctypes and other native code, which could switch the hook off;
#   - changing the filesystem (remove, rename, mkdir, chmod...).
# It also caps the address space. As with Node, this is an inner layer: deployments run
# the runner in a locked-down container (no network, read-only root, non-root, limits).
def __alt_sandbox():
    import os as _os
    import sys as _sys

    try:
        import resource as _resource

        _cap = 512 * 1024 * 1024
        _resource.setrlimit(_resource.RLIMIT_AS, (_cap, _cap))
    except (ImportError, ValueError, OSError):
        pass

    _roots = tuple({_os.path.realpath(p) + _os.sep for p in (_sys.prefix, _sys.base_prefix, _sys.exec_prefix)})
    _blocked_prefixes = ("subprocess.", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.forkpty",
                         "socket.", "ctypes.", "os.remove", "os.unlink", "os.rename", "os.rmdir", "os.mkdir",
                         "os.chmod", "os.chown", "os.link", "os.symlink", "os.truncate", "os.kill", "os.killpg",
                         "os.system", "os.putenv", "os.unsetenv", "shutil.", "pty.", "_posixsubprocess.",
                         "sys.addaudithook")

    _blocked_modules = {"ctypes", "_ctypes", "cffi", "mmap", "_posixsubprocess", "multiprocessing",
                        "_multiprocessing", "pty", "fcntl", "resource", "_testcapi", "_xxsubinterpreters",
                        "_interpreters", "gc"}

    def _hook(event, args):
        if event == "import":
            if str(args[0]).split(".")[0] in _blocked_modules:
                raise ImportError(f"module {args[0]} is not allowed")
            return
        if event == "open":
            path, mode = args[0], args[1]
            writing = isinstance(mode, str) and any(c in mode for c in "wax+")
            if not writing and isinstance(args[2], int):
                writing = bool(args[2] & (_os.O_WRONLY | _os.O_RDWR | _os.O_CREAT | _os.O_TRUNC | _os.O_APPEND))
            if writing:
                raise PermissionError("writing files is not allowed")
            if isinstance(path, int):
                return
            real = _os.path.realpath(path if isinstance(path, str) else _os.fsdecode(path))
            if not real.startswith(_roots):
                raise PermissionError("reading files is not allowed")
            return
        if event.startswith(_blocked_prefixes):
            raise PermissionError(f"{event} is not allowed")

    _sys.addaudithook(_hook)


__alt_sandbox()
del __alt_sandbox
