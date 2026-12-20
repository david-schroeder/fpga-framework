# SPDX-License-Identifier: SHL-2.1
# SPDX-FileCopyrightText: David Schröder 2026

"""Tool output inside and outside flow jobs.

Inside a pycrossflow job, tool output belongs in the job's crossflow.log, not on
the terminal (jobs run in parallel threads). pycrossflow sends what Python code
prints there itself, so the tool wrappers just print(); tools they start
themselves (notcl's TclTool) need their command line wrapped with logged().
Outside a job (scripts, the GUI actions) the command stays unchanged, and the
tool wrappers stay usable without pycrossflow installed.
"""

try:
    from pycrossflow import logged as _logged
except ImportError:  # pragma: no cover - pycrossflow not installed
    _logged = None


def logged(cmd: list) -> list:
    """`cmd`, wrapped so that inside a job its stdout and stderr go to the job's log."""
    cmd = [str(c) for c in cmd]
    return _logged(cmd) if _logged else cmd

