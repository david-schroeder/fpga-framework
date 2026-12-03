# SPDX-License-Identifier: SHL-2.1
# SPDX-FileCopyrightText: David Schröder 2026

"""Tool output inside and outside flow jobs.

Inside a pycrossflow job, tool output belongs in the job's crossflow.log, not on
the terminal (jobs run in parallel threads). Outside a job (scripts, the GUI
actions) both functions behave like plain print() and the unchanged command.
The tool wrappers stay usable without pycrossflow installed.
"""

try:
    from pycrossflow import job_log as _job_log, logged as _logged
except ImportError:  # pragma: no cover - pycrossflow not installed
    _job_log = lambda: None  # noqa: E731
    _logged = None


def logged(cmd: list) -> list:
    """`cmd`, wrapped so that inside a job its stdout and stderr go to the job's log."""
    cmd = [str(c) for c in cmd]
    return _logged(cmd) if _logged else cmd


def note(*args) -> None:
    """print(), or a line in the job's log inside a job."""
    log = _job_log()
    if log is None:
        print(*args, flush=True)
    else:
        with open(log, "a") as f:
            print(*args, file=f)
