# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2024 RVLab Contributors
# Modified by David Schröder 2026

"""Software: libsys and the programs (one per `sw` variant)."""

from flow import software
from flow.tools import build_sw, elf2mem

from crossflow import flow, Sw, Tools, Libsys, Elf


@flow.rule(Libsys, uses=[software.build_libsys, build_sw])
def libsys(c):
    """libsys.a: the small libc (printf, memcpy, ...) for static linking, built once per
    -march (sw.arch) and shared by every program with it."""
    arch = c[Sw].arch
    c.files("src/sw/sys/*", "src/sw/include/**")
    c[Tools].gcc

    def run(out):
        return Libsys(lib=software.build_libsys(out, arch))
    return run


@flow.rule(Elf, uses=[software, build_sw, elf2mem])
def program(c):
    """A program for the RISC-V CPU: src/sw/<sw.dir>/, crt0 and libsys. Reads the
    program's fields, not its name."""
    sw = c[Sw]
    name, arch = sw.dir, sw.arch
    required, optional = software.source_globs(name)
    c.files(*required)
    c.files(*optional, optional=True)
    c[Tools].gcc
    lib = c.need(Libsys)

    def run(out):
        return Elf(**software.build_program(out, name, arch, lib.lib))
    return run
