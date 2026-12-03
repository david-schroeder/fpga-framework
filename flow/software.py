# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2024 RVLab Contributors
# Modified by David Schröder 2026

"""Building software (libsys and programs): the steps of the former
pydesignflow Libsys and Program blocks, without the framework."""

from pathlib import Path

from .tools.build_sw import build_sw, build_static_lib

ROOT = Path(__file__).resolve().parent.parent
SW_DIR = ROOT / "src" / "sw"


def build_libsys(cwd: Path, arch: str) -> Path:
    """libsys.a from src/sw/sys/*.c: a small libc (printf, memcpy, ...)."""
    lib = cwd / "libsys.a"
    build_static_lib(cwd, sorted((SW_DIR / "sys").glob("*.c")), lib, arch=arch,
                     include_system=[SW_DIR / "include"], include_quote=[])
    return lib


def program_sources(name: str) -> list[Path]:
    """src/sw/<name>/*.S and *.c, then the shared src/sw/*.S and *.c (crt0)."""
    out = []
    for d in (SW_DIR / name, SW_DIR):
        out += sorted(d.glob("*.S")) + sorted(d.glob("*.c"))
    return out


def source_globs(name: str) -> tuple[list[str], list[str]]:
    """Globs (relative to the project root) of every file a program build reads:
    (required, optional)."""
    return ([f"src/sw/{name}/**", "src/sw/link.ld", "src/sw/include/**"],
            ["src/sw/*.S", "src/sw/*.c", "src/sw/*.h"])


def build_program(cwd: Path, name: str, arch: str, lib: Path) -> dict[str, Path]:
    """Compile and link program `name` into cwd: sw.elf, sw.mem, sw.disasm."""
    files = dict(elf=cwd / "sw.elf", mem=cwd / "sw.mem", disasm=cwd / "sw.disasm")
    build_sw(
        cwd=cwd,
        srcs=program_sources(name),
        ldscript=SW_DIR / "link.ld",
        output_elf_filename=files["elf"],
        output_disasm_filename=files["disasm"],
        output_mem_filename=files["mem"],
        arch=arch,
        static_libs=[lib],
        include_system=[SW_DIR / "include"],
        include_quote=[],
    )
    return files
