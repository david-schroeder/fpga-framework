# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2024 RVLab Contributors
# Modified by David Schröder 2026

"""The flow library: the program and testbench registries and the tool
wrappers (flow/tools/), without a flow framework.

The flow itself is the pycrossflow project in crossflow/ (`xflow ls`), which
turns these registries into its parameter space. Edit them to add a program
or a testbench.
"""

# Software
# --------

# Programs in src/sw/<name>/ (every .S/.c file there), one `sw` variant each;
# the first is the default
sw_dirs = [
    "minimal",
]
# -march per program (default: build_sw.cfg_arch)
sw_arch = {
}

# Testbenches
# -----------

# Module testbenches: src/tb/<name>.sv, wave file src/design/wave/<name>.do
# (system_tb is always there)
module_tbs = [
]
