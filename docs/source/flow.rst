Build flow
==========

All builds and simulations run through `pycrossflow
<https://github.com/david-schroeder/pycrossflow>`_, the successor of
PyDesignFlow. The flow is a *parameter space* plus *rules*. You ask for an
artifact kind at a point (``xflow get bitstream``) or at a sweep of points
(``xflow get elf sw='*'``), and the flow builds what that needs, once.
Steps with side effects, such as GUIs or programming the board, are
*actions* (``xflow do program``).

- ``crossflow/`` is the pycrossflow project. ``__init__.py`` declares the
  parameter space and the artifact kinds, and the rules live by area in
  ``sw.py``, ``rtl.py`` and ``fpga.py``.
- ``flow/`` holds what the rules run, without any framework: the registries
  in ``flow/__init__.py`` (programs, testbenches), the software build steps
  (``flow/software.py``) and the tool wrappers (``flow/tools/``).

.. code-block:: sh

   source setup_flow                         # toolchain, Questa, Vivado on PATH
   xflow ls                                  # parameters, kinds, rules, actions
   xflow get elf                             # build the default program (sw=minimal)
   xflow get bitstream                       # synthesis, place and route, bitstream
   xflow do program                          # load the bitstream into the board
   xflow do sim_gui                          # system_tb in the Questa GUI
   xflow do sim_gui sim.stage=pnrtime        # post-PNR timing simulation
   xflow show netlist                        # what it read, its deps, its files

Setup
-----

Install pycrossflow and the other requirements into a virtual environment.
``requirements.txt`` expects the pycrossflow checkout next to this one
(``../pycrossflow``):

.. code-block:: sh

   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt

``setup_flow`` (not in the repository) puts the RISC-V GCC, Questa and
Vivado on ``PATH``, sets ``XILINX_VIVADO`` and activates the virtual
environment, which provides ``xflow``.

The parameter space
-------------------

``xflow ls`` lists everything. The keys:

- ``sw``: the program, one variant per directory in ``sw_dirs``
  (``flow/__init__.py``), the first one the default. Its fields are
  ``sw.dir`` and ``sw.arch`` (``-march``; ``sw_arch`` sets it per program).
  Rules read the fields, not the name. The selected program is also the
  FPGA's initial memory (``INIT_MEM_FILE``), so ``xflow get bitstream
  sw=<program>`` builds a bitstream that boots it.
- ``board``: the FPGA board. One variant, ``nexys_video`` (the default),
  with ``board.part``, ``board.xdc`` (constraint files, in order),
  ``board.pincheck`` (the reference pinout the bitstream is checked
  against) and ``board.hw_device`` (the JTAG device to program). To add a
  board, add a ``Board`` subclass in ``crossflow/__init__.py``.
- ``sim.tb``: the testbench, ``system_tb`` (the default) or one of
  ``module_tbs``. ``sim.stage``: ``rtl`` (the default), ``synfunc``
  (post-synthesis functional) or ``pnrtime`` (post-PNR timing with SDF).
  Only ``system_tb`` has the netlist stages.
- ``simlib.name``: a Xilinx simulation library for Questa, ``unisims``,
  ``simprims`` or ``secureip``.
- ``tools.gcc``, ``tools.questa``, ``tools.vivado``: tool versions, derived
  from the environment. An upgrade changes exactly the artifacts that use
  the tool.

Assignments: ``key=value``, ``key=a,b`` (a sweep), ``key='*'`` (the whole
domain), ``key:=JSON`` (lists and dicts). Several sweeps form a product.
A typo fails before anything runs (``sim.stge=rtl``: did you mean
``sim.stage``?).

Kinds and actions
-----------------

.. list-table::
   :header-rows: 1

   * - Area
     - Kinds (``xflow get``)
     - Actions (``xflow do``)
   * - software (``crossflow/sw.py``)
     - ``libsys``, ``elf``
     -
   * - RTL and Questa (``crossflow/rtl.py``)
     - ``sources``, ``sim_lib`` (sticky), ``tb_batch``
     - ``sim_gui``, ``lint``
   * - Vivado (``crossflow/fpga.py``)
     - ``netlist``, ``implementation`` (both sticky), ``bitstream``
     - ``program``, ``rtl_elaborate``, ``slack_analysis``

Caching and the store
---------------------

Every artifact has an identity (its rule, the parameters it read, its
dependencies) and a fingerprint (also the rule's code, its source files and
the dependencies' fingerprints). Nothing reruns unless one of them changed.
Editing a program rebuilds that program and what uses it. Editing the RTL
reruns synthesis and the simulations, not the software. Results live in
``.crossflow/store/<id>/<fp>/`` (gitignored). ``xflow get ... --link DIR``
links them somewhere stable, ``xflow show <kind>`` prints where an artifact
is and what it read, and ``xflow gc`` drops everything but the latest
builds. A step's tool output is in ``crossflow.log`` in its directory.

``netlist``, ``implementation`` and ``sim_lib`` are *sticky*: after a
source change they are reused with a warning until you ask for a rebuild
with ``--force netlist,implementation`` (or ``--stale=rebuild``).

Parallelism: ``-j N`` sets the CPU slots (default: the CPU count).
``QUESTA_JOBS`` sets the number of parallel Questa jobs (default 4). Vivado
runs one job at a time.

Software
--------

Programs live in ``src/sw/<name>/`` and are listed in ``sw_dirs`` in
``flow/__init__.py``. ``xflow get elf sw=<name>`` builds one (``sw.elf``,
``sw.mem``, ``sw.disasm``). It is linked with ``src/sw/crt0.S``,
``src/sw/link.ld`` and ``libsys``, the small libc in ``src/sw/sys/``, which
is built once per ``-march``.

Testbenches
-----------

New module testbenches go in ``src/tb/<name>.sv`` and are added to
``module_tbs`` in ``flow/__init__.py``. ``xflow get tb_batch sim.tb=<name>``
runs one headless and ``xflow do sim_gui sim.tb=<name>`` opens it in the
Questa GUI with the wave file ``src/design/wave/<name>.do``. The GUI's "Save
Wave Format" button writes the file back.

From the PyDesignFlow commands
------------------------------

``shortcut.py`` and the ``flow <block> <task>`` commands are gone:

.. list-table::
   :header-rows: 1

   * - Old command
     - New command
   * - ``flow libsys build``
     - ``xflow get libsys``
   * - ``flow sw_<prog> build``
     - ``xflow get elf sw=<prog>``
   * - ``flow sw_<prog> run`` (not implemented)
     - removed
   * - ``flow srcs srcs``, ``flow srcs lint``
     - ``xflow get sources``, ``xflow do lint``
   * - ``flow simlibs_questa unisims|simprims|secureip``
     - ``xflow get sim_lib simlib.name=unisims|simprims|secureip``
   * - ``flow fpga_top syn|pnr|bitstream``
     - ``xflow get netlist|implementation|bitstream``
   * - ``flow fpga_top program|rtl_elaborate|slack_analysis``
     - ``xflow do program|rtl_elaborate|slack_analysis``
   * - ``flow system_tb sim_rtl_questa``
     - ``xflow do sim_gui``
   * - ``flow system_tb sim_synfunc_questa|sim_pnrtime_questa``
     - ``xflow do sim_gui sim.stage=synfunc|pnrtime``
   * - ``flow <tb> sim_rtl_questa``, ``flow <tb> sim_rtl_questa_batch``
     - ``xflow do sim_gui sim.tb=<tb>``, ``xflow get tb_batch sim.tb=<tb>``
   * - ``flow <tb> sim_*_xsim``
     - removed (Questa only)
   * - ``-R`` (rebuild dependencies)
     - ``--force <kind>,...`` or ``--stale=rebuild``
   * - ``-d`` (dry run)
     - ``--dry``
   * - ``build/<block>/<task>/``
     - ``.crossflow/store/<id>/<fp>/`` (``xflow show``, ``--link DIR``)
