"""Test-only Landlock helpers.

The shipped policy allows exactly one statically linked Codex binary. The
Python stand-in needs its interpreter, its loader and its own folder, so tests
that run it under a real Landlock policy use stand_in_policy instead. That
policy is weaker than the shipped one (the loader can run other programs) and
exists only so the tests can watch the kernel deny the stand-in's attempts.
"""

import os
import shutil
import sys

from app.adapters.agents import landlock
from app.adapters.agents.codex import CALLBACK_PORT, CONNECT_PORTS, SYSTEM_READ


def executable_closure(program: str, search_path: str) -> tuple[str, ...]:
    """The files the kernel must allow to execute program: itself, a script's interpreter
    (following /usr/bin/env) and each ELF loader."""
    found: list[str] = []
    pending = [program]
    while pending and len(found) < 8:
        path = os.path.realpath(pending.pop())
        if path in found or not os.path.isfile(path):
            continue
        found.append(path)
        with open(path, "rb") as file:
            first = file.readline(256)
        if first.startswith(b"#!"):
            words = first[2:].decode(errors="replace").split()
            if words:
                pending.append(words[0])
                if os.path.basename(words[0]) == "env" and len(words) > 1:
                    located = shutil.which(words[1], path=search_path)
                    if located:
                        pending.append(located)
        else:
            loader = landlock._elf_interpreter(path)
            if loader:
                pending.append(loader)
    return tuple(found)


def stand_in_policy(provider, binary: str):
    """A drop-in for CodexProvider.restriction_policy that lets the Python stand-in run."""
    if not landlock.supported():
        return None, "unsupported_system"
    here = os.path.dirname(os.path.realpath(binary))
    prefixes = {sys.prefix, sys.base_prefix}
    return landlock.Policy(
        executables=executable_closure(binary, os.environ.get("PATH", os.defpath)),
        read_beneath=SYSTEM_READ + (str(provider.root), here, *sorted(prefixes)),
        write_beneath=(str(provider.root), here),
        write_files=("/dev/null",),
        connect_ports=CONNECT_PORTS,
        bind_ports=(CALLBACK_PORT,),
    ), "enforced"
