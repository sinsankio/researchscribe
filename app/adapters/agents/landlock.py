"""Linux Landlock restrictions for agent provider child processes.

ResearchScribe never restricts itself. It starts a small wrapper process
(`Policy.command`) that sets no_new_privs, applies the policy to itself and then
executes the provider, so the provider and every descendant inherit rules they
cannot lift. A separate probe process (`self_test`) applies the same policy and
confirms the kernel really denies a program launch, a connection, a write and a
read before the provider is started.
"""

from dataclasses import dataclass, field
import ctypes
import json
import os
import socket
import struct
import subprocess
import sys


SYS_CREATE_RULESET, SYS_ADD_RULE, SYS_RESTRICT_SELF = 444, 445, 446
CREATE_RULESET_VERSION = 1
PR_SET_NO_NEW_PRIVS = 38
RULE_PATH_BENEATH, RULE_NET_PORT = 1, 2
MIN_ABI = 4

FS_EXECUTE = 1 << 0
FS_WRITE_FILE = 1 << 1
FS_READ_FILE = 1 << 2
FS_READ_DIR = 1 << 3
FS_REMOVE_DIR = 1 << 4
FS_REMOVE_FILE = 1 << 5
FS_MAKE_CHAR = 1 << 6
FS_MAKE_DIR = 1 << 7
FS_MAKE_REG = 1 << 8
FS_MAKE_SOCK = 1 << 9
FS_MAKE_FIFO = 1 << 10
FS_MAKE_BLOCK = 1 << 11
FS_MAKE_SYM = 1 << 12
FS_REFER = 1 << 13
FS_TRUNCATE = 1 << 14
FS_WRITE = (FS_WRITE_FILE | FS_REMOVE_DIR | FS_REMOVE_FILE | FS_MAKE_CHAR | FS_MAKE_DIR | FS_MAKE_REG
            | FS_MAKE_SOCK | FS_MAKE_FIFO | FS_MAKE_BLOCK | FS_MAKE_SYM | FS_REFER | FS_TRUNCATE)
FS_READ = FS_READ_FILE | FS_READ_DIR
FILE_ACCESS = FS_EXECUTE | FS_WRITE_FILE | FS_READ_FILE | FS_TRUNCATE
NET_BIND_TCP, NET_CONNECT_TCP = 1 << 0, 1 << 1


class LandlockError(OSError):
    pass


def _libc():
    return ctypes.CDLL(None, use_errno=True)


def abi() -> int:
    """The kernel's Landlock ABI version, or 0 when Landlock is unavailable."""
    if sys.platform != "linux":
        return 0
    try:
        version = _libc().syscall(SYS_CREATE_RULESET, None, ctypes.c_size_t(0), ctypes.c_uint32(CREATE_RULESET_VERSION))
    except (OSError, AttributeError):
        return 0
    return max(int(version), 0)


def supported() -> bool:
    return abi() >= MIN_ABI


def _elf_interpreter(path: str) -> str | None:
    """The PT_INTERP loader of a 64-bit little-endian ELF executable, if any."""
    with open(path, "rb") as file:
        header = file.read(64)
        if header[:4] != b"\x7fELF" or header[4] != 2 or header[5] != 1:
            return None
        phoff, = struct.unpack_from("<Q", header, 0x20)
        phentsize, phnum = struct.unpack_from("<HH", header, 0x36)
        for index in range(phnum):
            file.seek(phoff + index * phentsize)
            kind, = struct.unpack("<I", file.read(4))
            if kind == 3:
                file.seek(phoff + index * phentsize + 8)
                offset, = struct.unpack("<Q", file.read(8))
                file.seek(phoff + index * phentsize + 32)
                size, = struct.unpack("<Q", file.read(8))
                file.seek(offset)
                return file.read(size).rstrip(b"\0").decode()
    return None


def static_executable(program: str) -> str | None:
    """The real path of program if it is a statically linked ELF executable.

    Only such a binary can be the single file a restricted process may execute.
    A dynamically linked program needs its loader to be executable too, and the
    loader can run any other program, so ResearchScribe refuses to restrict one.
    """
    path = os.path.realpath(program)
    try:
        with open(path, "rb") as file:
            if file.read(4) != b"\x7fELF":
                return None
        return path if _elf_interpreter(path) is None else None
    except (OSError, struct.error, UnicodeDecodeError):
        return None


@dataclass(frozen=True)
class Policy:
    """What a restricted process may still do. Everything else in the handled sets is denied."""

    executables: tuple[str, ...] = ()
    read_beneath: tuple[str, ...] = ()
    write_beneath: tuple[str, ...] = ()
    write_files: tuple[str, ...] = ()
    connect_ports: tuple[int, ...] = ()
    bind_ports: tuple[int, ...] = ()
    handled_fs: int = field(default=FS_EXECUTE | FS_WRITE | FS_READ)

    def apply(self):
        """Restrict the calling process. Call only in a child that is about to exec."""
        libc = _libc()
        if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
            raise LandlockError(ctypes.get_errno(), "no_new_privs")
        attr = ctypes.create_string_buffer(struct.pack("=QQ", self.handled_fs, NET_BIND_TCP | NET_CONNECT_TCP))
        ruleset = libc.syscall(SYS_CREATE_RULESET, attr, ctypes.c_size_t(16), ctypes.c_uint32(0))
        if ruleset < 0:
            raise LandlockError(ctypes.get_errno(), "create_ruleset")
        try:
            grants: dict[str, int] = {}
            for path in self.executables:
                grants[path] = grants.get(path, 0) | FS_EXECUTE | FS_READ_FILE
            for path in self.read_beneath:
                grants[path] = grants.get(path, 0) | FS_READ
            for path in self.write_beneath:
                grants[path] = grants.get(path, 0) | FS_READ | FS_WRITE
            for path in self.write_files:
                grants[path] = grants.get(path, 0) | FS_READ_FILE | FS_WRITE_FILE
            for path, access in grants.items():
                self._add_path(libc, ruleset, path, access & self.handled_fs)
            for port in self.connect_ports:
                self._add_port(libc, ruleset, NET_CONNECT_TCP, port)
            for port in self.bind_ports:
                self._add_port(libc, ruleset, NET_BIND_TCP, port)
            if libc.syscall(SYS_RESTRICT_SELF, ruleset, ctypes.c_uint32(0)) != 0:
                raise LandlockError(ctypes.get_errno(), "restrict_self")
        finally:
            os.close(ruleset)

    @staticmethod
    def _add_path(libc, ruleset: int, path: str, access: int):
        try:
            descriptor = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except FileNotFoundError:
            return
        try:
            if not os.path.isdir(path):
                access &= FILE_ACCESS
            if not access:
                return
            rule = ctypes.create_string_buffer(struct.pack("=Qi", access, descriptor))
            if libc.syscall(SYS_ADD_RULE, ruleset, ctypes.c_int(RULE_PATH_BENEATH), rule, ctypes.c_uint32(0)) != 0:
                raise LandlockError(ctypes.get_errno(), f"add_rule {path}")
        finally:
            os.close(descriptor)

    @staticmethod
    def _add_port(libc, ruleset: int, access: int, port: int):
        rule = ctypes.create_string_buffer(struct.pack("=QQ", access, port))
        if libc.syscall(SYS_ADD_RULE, ruleset, ctypes.c_int(RULE_NET_PORT), rule, ctypes.c_uint32(0)) != 0:
            raise LandlockError(ctypes.get_errno(), f"add_rule port {port}")


    def to_json(self) -> str:
        return json.dumps({
            "executables": self.executables, "read_beneath": self.read_beneath, "write_beneath": self.write_beneath,
            "write_files": self.write_files, "connect_ports": self.connect_ports, "bind_ports": self.bind_ports, "handled_fs": self.handled_fs,
        })

    @classmethod
    def from_json(cls, text: str) -> "Policy":
        values = json.loads(text)
        return cls(**{key: tuple(value) if isinstance(value, list) else value for key, value in values.items()})

    def command(self, argv: list[str]) -> list[str]:
        """A command that applies this policy to a fresh process and then executes argv."""
        return [sys.executable, "-I", "-S", __file__, "exec", self.to_json(), "--", *argv]


@dataclass(frozen=True)
class SelfTest:
    launch_blocked: bool
    network_blocked: bool
    write_blocked: bool
    read_blocked: bool

    @property
    def passed(self):
        return self.launch_blocked and self.network_blocked and self.write_blocked and self.read_blocked

    @property
    def files_blocked(self):
        return self.write_blocked and self.read_blocked


def self_test(policy: Policy, forbidden_write: str, forbidden_read: str, probe_program: str = "/bin/true") -> SelfTest:
    """Run a separate process under the policy and confirm the kernel denies a launch, a connection,
    a write and a read. forbidden_write must not exist yet; forbidden_read must be a readable directory."""
    try:
        output = subprocess.run(
            [sys.executable, "-I", "-S", __file__, "selftest", policy.to_json(), probe_program, forbidden_write, forbidden_read],
            capture_output=True, text=True, timeout=10, env={"PATH": os.defpath},
        )
        values = json.loads(output.stdout)
        if not isinstance(values, dict):
            values = {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        values = {}
    finally:
        if os.path.lexists(forbidden_write):
            os.unlink(forbidden_write)
    return SelfTest(*(values.get(name) is True for name in ("launch", "network", "write", "read")))


def _probe(policy: Policy, probe_program: str, forbidden_write: str, forbidden_read: str):
    results = {"launch": False, "network": False, "write": False, "read": False}
    try:
        policy.apply()
    except OSError:
        return results
    try:
        subprocess.run([probe_program], timeout=5)
    except PermissionError:
        results["launch"] = True
    except (OSError, subprocess.TimeoutExpired):
        pass
    probe = socket.socket()
    try:
        probe.settimeout(2)
        probe.connect(("127.0.0.1", 9))
    except PermissionError:
        results["network"] = True
    except OSError:
        pass
    finally:
        probe.close()
    try:
        with open(forbidden_write, "x"):
            pass
    except PermissionError:
        results["write"] = True
    except OSError:
        pass
    try:
        os.listdir(forbidden_read)
    except PermissionError:
        results["read"] = True
    except OSError:
        pass
    return results


if __name__ == "__main__":
    command, policy_text = sys.argv[1], sys.argv[2]
    if command == "exec":
        separator = sys.argv.index("--")
        program = sys.argv[separator + 1:]
        try:
            Policy.from_json(policy_text).apply()
        except OSError as error:
            sys.exit(f"ResearchScribe could not apply the execution restrictions: {error}")
        os.execv(program[0], program)
    elif command == "selftest":
        print(json.dumps(_probe(Policy.from_json(policy_text), *sys.argv[3:6])))
