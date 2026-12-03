# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2024 RVLab Contributors
# Modified by David Schröder 2026

"""RTL and Questa: the sources, the Xilinx simulation libraries, testbench
simulations (tb_batch; the sim_gui action) and lint (action)."""

import shutil
import subprocess

from flow.tools import questasim

from crossflow import (flow, ROOT, Sim, Simlib, Tools, one_file, vivado_dir, Elf, Sources,
                       SimLib, TbBatch, Netlist, Implementation)

QUESTA = {"cpu": 1, "questa": 1}
# Directories under src/rtl/ whose pkg/*.sv come first, in this order
PKG_DIRS = ["fpga"]
SYSTEM_TB = "system_tb"


# ---------------------------------------------------------------------------
# Sources and libraries
# ---------------------------------------------------------------------------

@flow.rule(Sources)
def srcs(c):
    """RTL + verification sources: the packages first, then src/rtl/*/*.sv, *.v;
    INIT_MEM_FILE is the point's program (sw)."""
    pkg = [f for d in PKG_DIRS for f in c.files(f"src/rtl/{d}/pkg/*.sv")]
    design = c.files("src/rtl/*/*.sv") + c.files("src/rtl/*/*.v", optional=True)
    tb = c.files("src/tb/*.sv")
    viv = c[Tools].vivado
    init = c.need(Elf)

    def run(out):
        glbl = vivado_dir(viv) / "data/verilog/src/glbl.v"
        return Sources(design_srcs=pkg + design, tb_srcs=tb + [glbl], include_dirs=[],
                       defines={"INIT_MEM_FILE": str(init.mem)}, xcis=[])
    return run


@flow.rule(SimLib, sticky=True, resources=QUESTA, uses=[questasim])
def simlib(c):
    """A Xilinx simulation library compiled for Questa (simlib.name; sticky). unisims and
    simprims share their sources and differ only in XIL_TIMING."""
    name, viv = c[Simlib].name, c[Tools].vivado
    c[Tools].questa

    def run(out):
        d = vivado_dir(viv)
        if name == "secureip":
            srcs = [str(f) for f in (d / "data/secureip").glob("**/*.vp")]
        else:
            srcs = [str(f) for f in (d / "data/verilog/src/unisims").glob("*.v")]
        defines = {} if name == "unisims" else {"XIL_TIMING": 1}
        return SimLib(lib=questasim.compile(srcs, out, name, defines=defines))
    return run


# ---------------------------------------------------------------------------
# Testbenches
# ---------------------------------------------------------------------------

# Libraries per simulation stage
TB_LIBS = {"rtl": ["unisims"], "synfunc": ["unisims", "secureip"],
           "pnrtime": ["simprims", "secureip"]}


def _tb(c, batch: bool):
    """Plan a testbench simulation in Questa (sim.tb, sim.stage) and return sim(work),
    which runs it in work. Module testbenches have only an RTL simulation; system_tb also
    runs on the synthesized (synfunc) or placed and routed netlist with SDF (pnrtime)."""
    s = c[Sim]
    tb, stage = s.tb, s.stage
    if stage != "rtl" and tb != SYSTEM_TB:
        c.skip(f"{tb} has only an RTL simulation")
    src = c.need(Sources)
    libs = [c.need(SimLib, {"simlib.name": n}) for n in TB_LIBS[stage]]
    netlist = {"synfunc": Netlist, "pnrtime": Implementation}.get(stage)
    netlist = netlist and c.need(netlist)
    # XADC temperature input file of system_tb
    design_txt = one_file(c, "src/design/ip/design.txt") if tb == SYSTEM_TB else None
    wave_do = ROOT / "src" / "design" / "wave" / f"{tb}.do"

    def sim(work):
        verilog = src.design_srcs + src.tb_srcs
        kw = {}
        if stage == "synfunc":
            verilog = verilog + [netlist.verilog_funcsim]
        if stage == "pnrtime":
            verilog = verilog + [netlist.verilog_timesim]
            kw["sdf"] = {"system_tb/board_i/DUT": netlist.sdf}
        if design_txt:
            shutil.copyfile(design_txt, work / "design.txt")
        questasim.simulate(verilog, [tb, "glbl"], cwd=work, include_dirs=src.include_dirs,
                           defines=src.defines, libs=[x.lib for x in libs],
                           batch_mode=batch, wave_do=wave_do, **kw)
    return sim


@flow.rule(TbBatch, resources=QUESTA, uses=[questasim, _tb])
def tb_batch(c):
    """A testbench headless in Questa (sim.tb, sim.stage)."""
    sim = _tb(c, batch=True)

    def run(out):
        sim(out)
        return TbBatch(dir=out)
    return run


@flow.action
def sim_gui(c):
    """A testbench in the Questa GUI (sim.tb; system_tb also sim.stage=synfunc|pnrtime),
    with the wave file src/design/wave/<tb>.do ("Save Wave Format" writes it back)."""
    return _tb(c, batch=False)


# ---------------------------------------------------------------------------
# Lint
# ---------------------------------------------------------------------------

LINT_RULES = [
    'always-comb',
    'always-comb-blocking',
    'always-ff-non-blocking',
    'case-missing-default',
    'explicit-function-lifetime',
    'explicit-function-task-parameter-type',
    'explicit-parameter-storage-type',
    'explicit-task-lifetime',
    'forbid-consecutive-null-statements',
    'forbid-defparam',
    'forbid-line-continuations',
    'generate-label',
    'module-begin-block',
    'module-filename',
    'module-parameter',
    'module-port',
    'one-module-per-file',
    'package-filename',
    'packed-dimensions-range-ordering',
    # 'port-name-suffix',
    'undersized-binary-literal',
    'v2001-generate-begin',
    'void-cast',
]


@flow.action
def lint(c):
    """Static code quality assessment of the RTL (.sv) with verible-verilog-lint."""
    src = c.need(Sources)

    def run(work):
        lint_srcs = [str(f) for f in src.design_srcs if f.suffix != '.v']
        try:
            subprocess.check_call(['verible-verilog-lint', '--ruleset', 'none',
                                   '--rules', ",".join(LINT_RULES)] + lint_srcs, cwd=work)
        except subprocess.CalledProcessError as e:
            print(f"WARNING: verible-verilog-lint returned {e.returncode} errors.")
        else:
            print("Lint returned no errors.")
    return run
