# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2024 RVLab Contributors

from notcl import TclTool
from .joblog import logged

class Vivado(TclTool):
    called_object_pos = "last"
    
    def cmdline(self):
        return logged(["vivado",
            "-mode", "tcl",
            #"-nolog",
            "-nojournal",
            "-source", self.script_name()
        ])
