FPGA Project Template
=====================

(REUSE / Documentation badges go here)

This repository contains a base framework for FPGA projects.
Specifically, it is geared towards endeavours involving software-capable RISC-V targets.
It is currently aimed at the Nexys Video FPGA board; it may be extended to other boards in the future.

To create a project based off of this one, fork this repository / copy its contents as a zip, then:
- Replace all instances of %PROJECT% in the repo with your project's name
- Rename any files or directories you deem necessary (`src/rtl/project` etc.)
- Adjust the top-level structure, XDC configuration etc. to your liking
- Build your project! The default documentation in *docs/* provides an overview of the built-in tooling.
  Generate its HTML via `make html` in the documentation directory.

Build flow
----------

The flow runs on [pycrossflow](https://github.com/david-schroeder/pycrossflow), expected as a checkout next to this one (`../pycrossflow`, see *requirements.txt*).
`crossflow/` declares the parameter space, the artifact kinds and the rules; `flow/` holds the program and testbench registries and the tool wrappers.

```sh
xflow ls                              # parameters, kinds, rules, actions
xflow get elf sw=minimal              # build a program
xflow get bitstream                   # synthesis, place and route, bitstream
xflow do program                      # load the bitstream into the board
xflow do sim_gui sim.tb=system_tb     # a testbench in the Questa GUI
```

*docs/source/flow.rst* describes the parameter space, caching and how the old `flow <block> <task>` commands map to `xflow`.

This project is based off of the [TU Berlin's RISC-V Lab](https://github.com/tub-msc/rvlab).
