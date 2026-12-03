# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2024 RVLab Contributors
# Modified by David Schröder 2026

"""Vivado: synthesis and place and route (both sticky) and the bitstream for the
selected board; RTL elaboration, slack analysis and programming the board are
actions."""

import datetime
from pathlib import Path

from flow.tools import pincheck
from flow.tools.vivado import Vivado

from crossflow import (flow, CPUS, Board, Tools, one_file, Sources, Netlist, Implementation,
                       Bitstream)

NAME = "fpga_top"  # top-level module
VIVADO = {"cpu": min(8, CPUS), "vivado": 1}


def generate_reports(cwd: Path, t: Vivado) -> dict[str, Path]:
    """Waive known checks, then write the utilization, timing, QoR, methodology and DRC
    reports."""
    disable_methodology_checks = [
        "XDCH-2",
        "XDCB-5",
        "REQP-1959",
        "SYNTH-6",
        "SYNTH-15",
        "TIMING-47",
        "TIMING-9",
        "TIMING-10",
        "TIMING-18",
        "PDRC-190",  # Suboptimally placed synchronized register chain
    ]
    disable_drc_checks = [
        "BUFC-1",  # Input buffer with no load
        "REQP-1839",  # RAMB36 async control check (potential problem?)
        "REQP-1709",  # clock output buffering
    ]
    t.get_methodology_checks(disable_methodology_checks).set_property('IS_ENABLED', 'FALSE')
    t.get_drc_checks(disable_drc_checks).set_property('IS_ENABLED', 'FALSE')

    t.create_waiver(strings="io_wrapper_i/tdo_flop_i", id="TIMING-14", description="Needed for TDO")

    r = {k: cwd / f"{NAME}.{k}.txt"
         for k in ("utilization", "timing_summary", "qor_assessment", "methodology", "drc")}
    t.report_utilization(file=r["utilization"])
    t.report_timing_summary(file=r["timing_summary"])
    t.report_qor_assessment(file=r["qor_assessment"])
    t.report_methodology(file=r["methodology"])
    t.report_drc(file=r["drc"])
    return r


def read_design(t: Vivado, src, xdc: list[Path]) -> list[str]:
    """Read the RTL, IP and constraints into Vivado; returns the -verilog_define
    arguments for synth_design."""
    t.read_verilog(src.design_srcs)
    for xci in src.xcis:
        t.import_ip(xci)
    for x in xdc:
        t.read_xdc(x)
    defines = []
    for k, v in src.defines.items():
        defines += ['-verilog_define', f"{k}={v}"]
    return defines


@flow.rule(Netlist, sticky=True, resources=VIVADO, uses=[generate_reports, read_design, Vivado])
def syn(c):
    """Synthesize the FPGA netlist from the RTL sources (sticky)."""
    board = c[Board]
    part = board.part
    xdc = [one_file(c, x) for x in board.xdc]
    c[Tools].vivado
    src = c.need(Sources)

    def run(out):
        dcp, funcsim = out / f"{NAME}.dcp", out / f"{NAME}.funcsim.v"
        with Vivado(cwd=out) as t:
            t.set_part(part)
            defines = read_design(t, src, xdc)
            t.synth_design(top=NAME, part=part,
                           directive="PerformanceOptimized",
                           flatten_hierarchy="rebuilt",  # choices: full, none, rebuilt
                           *defines)
            t.opt_design(directive="NoBramPowerOpt")
            t.write_checkpoint(dcp)
            t.write_verilog(funcsim, mode="funcsim")
            reports = generate_reports(out, t)
        return Netlist(dcp=dcp, verilog_funcsim=funcsim, reports=reports)
    return run


@flow.rule(Implementation, sticky=True, resources=VIVADO, uses=[generate_reports, Vivado])
def pnr(c):
    """Place and route the netlist (sticky)."""
    syn_ = c.need(Netlist)

    def run(out):
        files = dict(dcp=out / f"{NAME}.dcp", verilog_timesim=out / f"{NAME}.timesim.v",
                     verilog_funcsim=out / f"{NAME}.funcsim.v", sdf=out / f"{NAME}.sdf")
        with Vivado(cwd=out) as t:
            t.read_checkpoint(syn_.dcp)
            t.link_design(name=NAME)
            t.place_design()
            t.route_design()
            t.write_checkpoint(files["dcp"])
            t.write_verilog(files["verilog_funcsim"], mode="funcsim")
            t.write_verilog(files["verilog_timesim"], mode="timesim")
            t.write_sdf(files["sdf"])
            reports = generate_reports(out, t)
        return Implementation(**files, reports=reports)
    return run


@flow.rule(Bitstream, resources=VIVADO, uses=[pincheck, Vivado])
def bitstream(c):
    """Generate the bitstream and debug probes from the PNR result; fails if the design's
    pins don't match the board's reference pinout (board.pincheck)."""
    io_ref_csv = one_file(c, c[Board].pincheck)
    pnr_ = c.need(Implementation)

    def run(out):
        bit, ltx = out / f"{NAME}.bit", out / f"{NAME}.ltx"
        io_xml, io_rpt = out / f"{NAME}.io.xml", out / f"{NAME}.io_report.txt"
        with Vivado(cwd=out) as t:
            t.read_checkpoint(pnr_.dcp)
            t.link_design(name=NAME)

            t.report_io(format='xml', file=io_xml)
            pins_design = pincheck.signalpins_from_xml(io_xml)
            pins_ref = pincheck.signalpins_from_csv(io_ref_csv)
            report = pincheck.signalpins_check(pins_design, pins_ref)
            ts = datetime.datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            with open(io_rpt, "w") as f:
                f.write(f"Pin check report ({ts})\n")
                for line in report:
                    f.write(line + '\n')

            t.write_bitstream(bit)
            t.write_debug_probes(ltx)
        return Bitstream(bit_file=bit, ltx_file=ltx, io_rpt=io_rpt)
    return run


@flow.action
def program(c):
    """Load the bitstream into the FPGA (board.hw_device over JTAG)."""
    hw_device = c[Board].hw_device
    bit = c.need(Bitstream)

    def run(work):
        with Vivado(cwd=work) as t:
            t.open_hw_manager()
            t.connect_hw_server(allow_non_jtag=True)

            hw_targets = t.get_hw_targets()
            hw_target = t.lindex(hw_targets, 1)
            t.current_hw_target(hw_target)

            t.open_hw_target()

            device = t.get_hw_devices(hw_device)
            t.refresh_hw_device(device, update_hw_probes="false")
            t.set_property("PROBES.FILE", "", device)
            t.set_property("FULL_PROBES.FILE", "", device)
            t.set_property("PROGRAM.FILE", bit.bit_file, device)

            t.program_hw_devices(device)
    return run


@flow.action
def rtl_elaborate(c):
    """RTL elaboration in the Vivado GUI."""
    part = c[Board].part
    xdc = [one_file(c, x) for x in c[Board].xdc]
    src = c.need(Sources)

    def run(work):
        with Vivado(cwd=work, interact=True) as t:
            defines = read_design(t, src, xdc)
            t.synth_design(top=NAME, part=part, rtl=True, *defines)
            t.start_gui()
    return run


@flow.action
def slack_analysis(c):
    """Slack histogram and worst paths, to inspect timing in the Vivado GUI."""
    pnr_ = c.need(Implementation)

    def run(work):
        NUM_CRITICAL_PATHS = 10
        NUM_HISTOGRAM_BINS = 20

        with Vivado(cwd=work, interact=True) as t:
            t.read_checkpoint(pnr_.dcp)
            t.link_design(name=NAME)

            t.start_gui()

            # Global histogram
            t.create_slack_histogram(
                num_bins=NUM_HISTOGRAM_BINS,
                slack_less_than=2.5,
                significant_digits=3,
                name="project_wns_hist"
            )

            # Global worst paths
            t.report_timing(
                delay_type="max",
                input_pins=True,
                routable_nets=True,
                max_paths=NUM_CRITICAL_PATHS,
                name="project_worst_paths"
            )

            for clock_name in ["sys_clk"]:

                clk = t.get_clocks(clock_name)

                # worst paths
                worst_paths = t.get_timing_paths(
                    max_paths=NUM_CRITICAL_PATHS,
                    delay_type="max",
                    sort_by="slack",
                    to=clk
                )
                if str(worst_paths) != "":
                    print(worst_paths)
                    # we need endpoints instead of paths
                    worst_endpoints = t.get_property("ENDPOINT_PIN", worst_paths)

                    t.report_timing(
                        to=worst_endpoints,
                        delay_type="max",
                        input_pins=True,
                        routable_nets=True,
                        max_paths=NUM_CRITICAL_PATHS,
                        name=clock_name + "_worst_paths"
                    )

                    # histogram
                    t.create_slack_histogram(
                        num_bins=NUM_HISTOGRAM_BINS,
                        slack_less_than=2.5,
                        significant_digits=3,
                        name=clock_name + "_wns_hist",
                        to=clk
                    )
    return run
