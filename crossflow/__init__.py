# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2024 RVLab Contributors
# Modified by David Schröder 2026

"""The project's flow on pycrossflow: the parameter space and the artifact kinds.

The rules and actions live in the area modules beside this file (sw, rtl, fpga);
pycrossflow imports them all. The registries (programs, testbenches) and the tool
wrappers stay in the framework-free package `flow/` (flow/__init__.py, flow/tools/).
Usage: docs/source/flow.rst.

    xflow ls                                # parameters, kinds, rules, actions
    xflow get elf sw=minimal                # one program
    xflow get bitstream                     # synthesis, place and route, bitstream
    xflow do program                        # load the bitstream into the board
    xflow do sim_gui sim.tb=system_tb       # a testbench in the Questa GUI
"""

import functools
import os
import shutil
import subprocess
from pathlib import Path

from pycrossflow import Artifact, Axis, Flow, Group, Params

import flow as reg  # the registries: sw_dirs, sw_arch, module_tbs
from flow.tools.build_sw import cfg_arch, find_toolchain_prefix

ROOT = Path(__file__).resolve().parent.parent
CPUS = os.cpu_count() or 8

flow = Flow(resources={
    "cpu": CPUS,
    "questa": int(os.environ.get("QUESTA_JOBS") or 4),  # parallel Questa jobs
    "vivado": 1,
})

# ---------------------------------------------------------------------------
# Parameter space
# ---------------------------------------------------------------------------


@flow.config
class Sw(Group):
    """The program (src/sw/<dir>/), linked with crt0 and libsys. It is also the FPGA's
    initial memory (INIT_MEM_FILE). Rules read its fields, not its name."""
    dir: str
    arch: str = cfg_arch


def _program(name: str, default: bool) -> type:
    """The `sw` variant of program `name` (the first in sw_dirs is the default)."""
    clsname = "".join(p[:1].upper() + p[1:] for p in name.split("_"))
    ns = {"__module__": __name__, "__qualname__": clsname, "dir": name}
    if name in reg.sw_arch:
        ns["arch"] = reg.sw_arch[name]
    return type(clsname, (Sw,), ns, name=name, **({"default": True} if default else {}))


for _i, _d in enumerate(reg.sw_dirs):
    _program(_d, default=_i == 0)


@flow.config
class Board(Group):
    """The FPGA board: part, constraints (XDC, in this order), the reference pinout the
    bitstream's pins are checked against, and the device to program over JTAG. Paths are
    relative to the project root."""
    part: str
    xdc: list[str]
    pincheck: str
    hw_device: str


class NexysVideo(Board, default=True):
    """Digilent Nexys Video (Artix-7 200T)."""
    part = "xc7a200tsbg484-1"
    xdc = ["src/design/xdc/ddr.xdc", "src/design/xdc/fpga_top.xdc"]
    pincheck = "src/design/pincheck/pincheck.csv"
    hw_device = "xc7a200t_0"


@flow.config
class Simlib(Params, name="simlib"):
    """Xilinx simulation libraries compiled for Questa: unisims (functional), simprims
    (timing-annotated netlists), secureip (encrypted models)."""
    name: str = Axis("unisims", ["unisims", "simprims", "secureip"])


@flow.config
class Sim(Params, name="sim"):
    """Testbench simulations (tb_batch, sim_gui): the testbench, and for system_tb the
    stage (RTL, post-synthesis functional, post-PNR timing)."""
    tb: str = Axis("system_tb", ["system_tb"] + list(reg.module_tbs))
    stage: str = Axis("rtl", ["rtl", "synfunc", "pnrtime"])


@functools.lru_cache(maxsize=None)
def _first_line(*cmd: str) -> str:
    try:
        out = subprocess.run(list(cmd), capture_output=True, text=True, timeout=60)
        for line in (out.stdout + out.stderr).splitlines():
            if line.strip():
                return line.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "missing"


@flow.config
class Tools(Params, name="tools"):
    """Tool versions as derived values: an upgrade changes exactly the artifacts that
    read them."""

    @property
    def gcc(self) -> str:
        try:
            prefix, _ = find_toolchain_prefix()
        except Exception:
            return "missing"  # the build itself reports it
        return f"{shutil.which(prefix + 'gcc')}: {_first_line(prefix + 'gcc', '--version')}"

    @property
    def questa(self) -> str:
        return _first_line("vsim", "-version")

    @property
    def vivado(self) -> str:
        """The Vivado installation ($XILINX_VIVADO)."""
        return os.environ.get("XILINX_VIVADO", "missing")


def one_file(c, path: str) -> Path:
    """Declare one source file (relative to the project root) and return its path."""
    found = c.files(path, optional=True)
    if len(found) != 1:
        raise FileNotFoundError(f"{path}: expected one file, found {len(found)}")
    return found[0]


def vivado_dir(vivado: str) -> Path:
    """The Vivado installation read as `tools.vivado`, or a clear error."""
    if vivado == "missing":
        raise RuntimeError("XILINX_VIVADO is not set (source setup_flow)")
    return Path(vivado)


# ---------------------------------------------------------------------------
# Artifact kinds
# ---------------------------------------------------------------------------


class Libsys(Artifact):
    """libsys.a (src/sw/sys) for one -march."""
    lib: Path


class Elf(Artifact):
    """A built program: ELF, memory image (sw.mem) and disassembly."""
    elf: Path
    mem: Path
    disasm: Path


class Sources(Artifact):
    """RTL and testbench file lists, include directories, defines and IP (.xci)."""
    design_srcs: list[Path]
    tb_srcs: list[Path]
    include_dirs: list[Path]
    defines: dict[str, str]
    xcis: list[Path]


class SimLib(Artifact):
    """A Xilinx simulation library compiled for Questa."""
    lib: Path


class TbBatch(Artifact):
    """A testbench run headless in Questa."""
    dir: Path


class Netlist(Artifact):
    """Vivado synthesis."""
    dcp: Path
    verilog_funcsim: Path
    reports: dict[str, Path]


class Implementation(Artifact):
    """Vivado place and route."""
    dcp: Path
    verilog_timesim: Path
    verilog_funcsim: Path
    sdf: Path
    reports: dict[str, Path]


class Bitstream(Artifact):
    """Bitstream, debug probes and the pin check report."""
    bit_file: Path
    ltx_file: Path
    io_rpt: Path
