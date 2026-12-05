# LFCPNX timing fuzzers

Ports of `timing/fuzzers/LIFCL` to LFCPNX-100 (LFG672), producing
`database/LFCPNX/timing/{cells,interconnect}_<grade>.json` for speed grades
4-12 and M (`backanno -min`). No lapie / udb access is used.

Flow (`timing/tools/fuzzer_lfcpnx.mk`), per generated design:

1. Lattice Synthesis Engine + map + par (`radiant.sh`, readback bitstream).
2. `backanno -sp <grade>` for every grade, and `-min`.
3. The routed pips: `prjoxide unpack` of the readback bitstream.
4. Placement: Radiant's timing report (`timing -sethld`, the Cell/Site column of
   every reported path), par's `.pad` report for IO, and, for cells no report
   names, the routing itself (`timing/util/extract_route_cram.py`).
5. `extract_route_cram.py` traces every SDF interconnect arc from its sink pin
   back to its source pin through the decoded pips and the tile types' fixed
   connections / zero-bit pips, and writes the arc -> pips pickle that
   `timing/util/solve_interconnect.py` uses.

Then, from `timing/`: `tools/postprocess.mk FOLDER=output/LFCPNX` (needs yosys),
`util/solve_interconnect.py output/LFCPNX LFCPNX` (bounded least squares) and
`util/extract_cell_timings.py output/LFCPNX LFCPNX`.

Differences from the LIFCL generators: ECLKSYNC in front of every DDR edge
clock / ECLKDIV (LFCPNX map requires it), LFG672 pins (taken from par `.pad`
reports), and IO standards limited to ones par places together in a bank.

Known coverage limits of the route extraction (those arcs are left out of the
interconnect solve; cell timings come from the SDF and are unaffected):

- Clock nets through the TAPs at columns 14, 38 and 146, whose branch mux bits
  differ from the (LIFCL-derived) LFCPNX TAP tile types.
- IOLOGIC pins, and some LRAM / DSP pins: arcs whose trace does not reach the SDF
  source pin are left out.
- 05-clock / 23-pll-pins: PLL and ECLKDIV pins tied to constants (gen_clk leaves them
  unconnected; Radiant drives them from GND_net), and some clocks through bottom-side DCCs.
  (DCC, DCS and DLLDEL pins are mapped; the bottom-side DCCs' pin wires are one row
  above their BMID tile, and an unused PCLKDIV passes DCS clock input 0 through.)

12-dqsbuf-ivref: one DQSBUF_IVREF per bank (3, 4, 5) with every input registered, for the
IVREF_CORE IVREFI connections (tools/radiant-fuzz/infer_dqsbuf_conns.py; see
fuzzers/LFCPNX/037-ivref). Not part of the timing solve.

## Untimed switch classes (fabric clock entry, DCS, CIBTEST, span1 -> M, DLLDEL)

Classes that SKALP routed through but the database had no delay for (the K4 report). New
classifications (libprjoxide/prjoxide/src/pip_classes.rs) and designs:

- `JQn_CIBTEST` / `JFn_CIBTEST` take the `q` / `f` wire class: a hard block's output
  (`<block> -> JQn_CIBTEST -> JQn`) is then `<block> -> q` (measured: Radiant's routes show the
  test-mux input as an alias of JQn) plus `q -> q` (zero delay). Same for f.
- `dcsmux_internal`, `dcsmux -> dcs`, and the DCS clock-0 path through the PCLKDIV
  (`dcsmux -> pclkdiv`, `pclkdiv_internal`, `pclkdiv -> dcs`); DLLDEL as a block (`io33 -> dlldel`,
  `dlldel_internal`); global tracks HPRX / VPSX / HPBX 10 and up.
- **20-fabric-clk**: fabric-generated clocks (a register output) driving 48 registers each, the
  source register pinned next to a mid mux's PCLKCIB entry (par refuses a fabric clock whose
  source is elsewhere: "routed with generic routing resources"). Measures `jpclkcib{b,t,l,r}N ->
  j{v,h}pf_mid` / `jpclkcib*_mid_entry` for b0-b5, t0, t2-t5, l0-l3, r0-r3.
- **20c-fabric-clk-t1**: t1, which shares t0's CIB (R1C72; t0 from CIBMUXOUT D6, t1 from D7): two
  fabric clocks with their sources in that tile's slices C and D, the centre / other top entries /
  other mid muxes prohibited; par routes them through t0 and t1. t1 = 1-4 ps per hop (grade 9), as
  t0.
- **20b-fabric-clk-far**: the far entries r4-r8 / l4-l8, fed from CIBs 13 columns in (C146 /
  C13) in the CIB-only rows 19 / 28 / 46 / 55. With free placement par never uses them; it does
  when the four near entries of the side are taken by other fabric clocks and the centre CMUX
  tiles and the other mid muxes' entry tiles are prohibited (`ldc_prohibit`), with the sources
  pinned in the logic rows next to the far CIBs (gen_fabclk.py ENTRY_LIST / PROHIBIT). Forcing
  just the mid-mux arc with sv2udb (`\dm:arcs`) is accepted but gives no routed path to time.
- **21-m-input**: dense register-to-register copies (data on the slice M input). Radiant enters M
  from span-1 wires only in their own tile; `w1:span1w -> m` / `e1:span1w -> m` are given
  `span1w -> m` (timing_config.py `derived_classes`).
- **22-dlldel**: pad -> DLLDEL -> clock. The pad -> CLKIN connection is dedicated (no routing to
  trace), so `util/add_dlldel_timing.py` takes `io33 -> dlldel` from that SDF arc directly and
  adds the DLLDEL cell (CLKIN -> CLKOUT) to cells_<grade>.json.

Solve: the archived designs were re-extracted with the current database and extractor
(`tools/reextract_lfcpnx.sh <fuzzer dir>...`), then

    FREEZE_FROM=<dir with the previous interconnect_<grade>.json> \
    FREEZE_EXCEPT="_mid|mid -> |_mid_entry|dcc|dcs|cmux|hprx|vpsx|pclkdiv" \
        util/solve_interconnect.py output/LFCPNX LFCPNX
    util/add_dlldel_timing.py output/LFCPNX LFCPNX

FREEZE_FROM keeps every class that already has a value; FREEZE_EXCEPT re-solves the global clock
tree together with the new clock designs (a free solve of everything re-splits collinear classes
and raises the error on the older designs). `util/eval_interconnect.py` gives a json's error on
the routed arcs; `util/class_census.py` counts arcs per class. Grade-9 rms: core designs 44.4 ps
(unchanged), fabric-clock designs 39.5 ps (was 73.6 with the entries untimed), 05-clock 91 ps.
In this solve the near fabric-clock entries come out at 0-7 ps each: the rest of the path (mid -> dcc,
the CMUX and the HPRX / VPSX tree) already accounts for Radiant's delays. The far entries were
then solved with every other class frozen (FREEZE_FROM = the previous result): r4-r8 54-76 ps per
hop (grade 9), l4-l8 0-9 ps; on those arcs the model is within 2 ps of Radiant's.

## PLL reference / feedback muxes and edge clock dividers

**23-pll-pins:** eight more designs from 05-clock's generator. They were built with the current
database: 05-clock's archived FASMs predate the fixes and still carry unknown tiles.

**The extractor changes:**
- It places edge clock syncs and dividers. Sites come from par's report (`comp ... on ECLKDIV_CORE
  site ECLKDIV_CORE_R73C<74|73|72><A-D>` is bank 3 / 4 / 5, divider A-D), or from the routing.
- Their pins are the R73 wires `J<pin>_ECLKDIV_CORE_ECLKDIVB<bank>_<n>` /
  `J<pin>_ECLKSYNC_CORE_ECLKSYNC<bank>_<n>`.
- The pad -> REFMUX connections are fixed (fuzzers/LFCPNX/159-pll-refclk).

**New classes (pip_classes.rs):**
- PLL muxes: `io18 / io33 -> refmux`, `clk -> refmux`, `refmux_internal`, `clk -> fbkmux`,
  `fbkmux_internal`.
- Edge clocks: `cibmuxo -> eclkbank`, `eclkbank_internal`, `eclkbank -> eclksync`,
  `cibmuxo -> eclksync`, `eclksync -> eclkcasmux`, `eclkcasmux_internal`, `eclkcasmux -> eclkdiv`,
  `cibmuxo -> eclkdiv`, `lsr -> eclkdiv`.
- ECLKDIV outputs into the bottom mid mux: `jeclkdiv<n>_mid_entry` / `jeclkdiv<n> -> jvpf_mid`.
- `refmux -> pll` and `fbkmux -> pll` are the mux output under the PLL pin's name, so they are
  zero-delay.
- Several of these always occur together (e.g. `eclkbank -> eclksync` and `eclkbank_internal`).
  The solver splits their sum arbitrarily, and only the sum is meaningful.

**Solve:**

    FREEZE_FROM=<interconnect jsons of db 4a32c6e> FREEZE_EXCEPT="refmux|fbkmux|eclk|-> pll|pll ->" \
        util/solve_interconnect.py output/LFCPNX LFCPNX

**Result:** 27 new classes. The only existing classes that changed are `cibmuxo -> pll`,
`clk -> pll` and `lsr -> pll`.

Fit on the 05-clock and 23-pll-pins arcs through the new classes (grade 9):

| Arcs through | Count | rms |
|---|---|---|
| REFMUX | 87 | 139 ps |
| FBKMUX | 88 | 94 ps |
| edge clock | 613 | 46 ps |
| PLL fabric pins | 3641 | 25 ps (45 ps before) |

## 24-dqsbuf-pins: DQSBUF fabric input timing

**Design:** 156-dqsw-iologic's phy1 byte lane (DQSBUF at the AF4 group, ECLKSYNC / ECLKDIV / DDRDLL),
with every DQSBUF input from its own SCLK register. Run 1 uses DQSBUF. Run 2 uses DQSBUF_IVREF with
LVSTL IO types.

**Result:**
- **SDF:** in every grade's backanno SDF, the only DQSBUF timing check is `SETUPHOLD RST (posedge SCLK)`.
  It is already in cells_<grade>.json.
- **Timing report:** RST is the only DQSBUF endpoint. READ, PAUSE, RDCLKSEL, RSTSMCNT, SELCLK and the
  delay-control inputs are not endpoints, and they are not listed as unconstrained either.
- **Hold:** Radiant's own hold check on RST uses a library hold of -0.133 ns (grade M). The SDF writes
  it as 0.
- **Database:** primitives.json marks the untimed pins `"untimed": true`. Not part of the
  interconnect solve.

## 25-iologic-delay: IO logic delay cells' dynamic pins

**Designs** (`gen_iologic_delay.py`):
- **Runs 1-2:** four DQS groups covering every bank 3 / 4 / 5 SYSIO_B<n>_0* tile type: bank 3 PB150,
  bank 4 PB54 and PB66 (MID), bank 5 PB6.
  - Each group has a single-ended DQS and a plain DQSBUF. Every other pad of the group, the
    complement included, is a DQ.
  - Every DQ and DQS output goes through an OUTDELAYA (MARGIN_TEST_ENABLE ENABLED), with
    LOAD_N / MOVE / DIRECTION_LPDDR4_WT from registers and COUT_LPDDR4_WT captured.
  - Every DQ input goes through a DELAYA, with LOAD_N / MOVE / DIRECTION from registers and CFLAG
    captured (12-dqsbuf-ivref's generator, `DQ_DELAY=1`).
- **Run 3:** each group's DQS pad with DELAYA + IDDRX4 and no DQSBUF. A DQS pad's input cannot
  feed both a delay and its DQSBUF.

**Method:** `tools/radiant-fuzz/infer_iologic_conns.py` maps each pin to its CIB wire from the SDF arcs
and routes, relative to the pad pair's `_0` tile. `infer_report.txt` has every pin of every tile type.

**Results** (wires relative to the `_0` tile; the A pad uses `N1:`, the B pad `N1E1:`):

| Cell | Pin | Wire |
|---|---|---|
| OUTDELAYA | LOAD_N_LPDDR4_WT | JCIBMUXOUTD1 |
| OUTDELAYA | MOVE_LPDDR4_WT | JCIBMUXOUTC7 |
| OUTDELAYA | DIRECTION_LPDDR4_WT | JCIBMUXOUTD2 |
| OUTDELAYA | COUT_LPDDR4_WT | JQ6 |
| DELAYA | LOAD_N | JCIBMUXOUTC2 |
| DELAYA | MOVE | JCIBMUXOUTB2 |
| DELAYA | DIR | JCIBMUXOUTA2 |
| DELAYA | COUT (CFLAG) | JQ3 |

- **The same on every tile type.** The database had the OUTDELAYA connections only in SYSIO_B3_0,
  B4_0, B5_0, B5_0_DQS1 and B5_0_DQS3. Every measured pin agrees with those.
- **Missing connections added:** they were missing in B3_0_DQS1, B3_0_DQS3, B4_0_DQS1, B4_0_DQS1_MID,
  B4_0_DQS3 and B4_0_DQS3_MID, and are now written there.
  - The inputs were measured on all of them.
  - COUT_LPDDR4_WT was measured on some (A of B3_0_DQS1 / B4_0_DQS1, B of B3_0_DQS3 / B4_0_DQS3).
    Elsewhere it follows the same pattern. No route contradicts it.
- **DELAYA's dynamic pins** match the database (from LIFCL) on every tile type, A and B, on DQ and DQS
  pads.
- **Bits:**
  - A fabric-driven OUTDELAYA sets only OUTDELAYA.USED and MARGIN_TEST_ENABLE, as a constant-tied
    one does (157-dqsbuf-ivref).
  - A dynamic DELAYA sets LOAD_NMUX / MOVEMUX / DIRMUX, already in the database.
- **Decode check:** run 1 rebuilt as a normal bitstream gives 0 unknown bits and packs back to the
  same FASM.
  - 46 of the generator's 48 OUTDELAYAs were placed.
  - The timing flow's readback images show TAP_PLC bits at C134 as unknown. The TAP region of
    readback frames is not laid out like the tile grid.

## 26-pcie-pins: fabric pins of the PCIe link layer (PCIELL) and the PCS (PCSX4)

**Designs** (28, Radiant 2026.1): the PCIe PHY wrapper of Radiant's IP generator with every fabric pin of
the PCIELL and the PCSX4 on its own register, placed differently in each design.
- `gen_pcie_pins.py` writes designs 1-13. It needs the generated wrapper (`PCIE_IP_DIR`); it is Lattice's and
  not included.
- `gen_batch2.py` writes designs 14-25 (`PCS_TIES=1`): the PCS pins the wrapper ties to 0 also get registers,
  and each design leaves a different set of clock pins off (`clkoff.json`).
- Designs 26-28 (`PCS_TIES=1 SCAN_PINS=1`) add the scan and test pins.
- `build_pin.sh` builds one design and stops on any licence message.

**Method:** `tools/radiant-fuzz/infer_pcie_conns.py` (`--vote --clkoff=clkoff.json --write`) traces each pin's
SDF arc through the decoded routing to one CIB wire in row 1. Clock pins have no data arc; a clock pin's wire
is the one that is on the clock net in exactly the designs where the pin was driven.

**Results:**
- **Pins:** 1426 unanimous, 5 voted (one stray arc each), none unresolved; plus 30 clock and refclk mux
  connections. 1461 conns in total. No wire is used twice. Five of the unanimous pins have only 3 arcs:
  PCIELL `SCAN_RST`, and PCS `SCAN_CLK`, `SCAN_RST`, `ACTMD`, `ALTCLK_SEL`.
- **Names:** `J<pin>_PCIELL_CORE_PCIELL0` in PCIE_LL; `J<pin>_PCS_CORE_PCS<k>` in PCS_<k> for PCSX4 pin
  `CH<k>_<pin>`. [PINS.md](26-pcie-pins/PINS.md) has every pin.
- **Clock outputs:** `LINK0_CKUSRO` drives the top mid mux's `JPCIEUSRCLK0`. `LINK1_CKUSRO` on
  `JPCIEUSRCLK1` is by elimination.
- **Pins that must be driven low:** 532 PCS pins, 2 PCIELL pins and 4 pins of the reference clock mux
  (PCSREFMUX8) in `LFCPNX/tied_inputs.json`. An open CIB input reads 1, so leaving them open changes the
  configuration. Which of the mux's three select pins is on which of its wires is not known (same net).
- **Fixed wiring:** 897 PCIELL-PCSX4 pairs (mostly PIPE) and 3 inside the PCS are hard-wired. They are in
  `LFCPNX/fixed_pairs.json` in the database, with each pair's lane and the MODESEL values that use it.
  Radiant's mapper rejects a design with two of the pairs swapped.
- **Not located:** `CH<k>_AUXCLK`, which Radiant ties to constant 1 (an open input reads 1 as well).
- **Ports:** `LFCPNX/primitive_ports.json` in the database (`write_primitive_ports.py`) relates the ports of PCIELL, PCSX4 and
  PCSREFMUX to these pins. Some buses are numbered differently: PCIELL `LMMIOFFSET` / `UCFG_ADDR` and PCSX4
  `CH<k>_PIPE_TX_DEEMPH` bit i is pin i + 2. It also lists the pads, the inputs to leave open and the outputs with no known wire.

17-osc-pins / 18-eclk-pins: the oscillator and the HP-bank edge-clock blocks, for their fabric
connections (tools/radiant-fuzz/infer_edge_block_conns.py, check_eclk_routing.py). Not part of the
timing solve.

## DDR cell timings (DQSBUF, DDRDLL, ECLKSYNC, ECLKDIV, x4 DQ IO logic)

These come from one Radiant build of a reference x4 LPDDR4 PHY (4 byte lanes, DQSBUF, DDRDLL, two
ECLKSYNCs, ECLKDIV, ODDRX4DQ / TSHX4DQ / IDDRX4DQ with DELAYA, ODDRX4DQS / TSHX4DQS, ODDRX4 +
DELAYB). The design itself is not part of this repository.
- Build: the CLI flow (LSE, postsyn, map, par) at the operating condition of the other tables
  (postsyn's default). An industrial build gives LUT4 / FF delays 1-2 % off the tables; this one
  matches them exactly.
- Backannotation: grades 4-12 and -min.
- Extraction: `extract_cell_timings.py <folder> LFCPNX --out=<dir>`, then
  `merge_cell_timings.py <dir> LFCPNX`. The merge adds only cell types the tables lack and leaves the
  others (LUT4, FF, IOLOGIC:ODDRXN[:DELAYED]) as they are.

Radiant's SDF names the x4 gearing cells MODDRXN / MTDDRXN / MIDDRXN inside a per-pad `*_IOL` cell.
The extractor gives each arc to its sub-cell by its pins:
- an IOL with input gearing is a DQ / DMI pin: IOLOGIC:ODDRX4DQ, TSHX4DQ, IDDRX4DQ (:DELAYED, as the
  input goes through DELAYA);
- one with only output and tristate gearing is a DQS pin: IOLOGIC:ODDRX4DQS, TSHX4DQS;
- a plain ODDRXN (CA / CK) keeps the existing IOLOGIC:ODDRXN[:DELAYED] entries.

The SDF pin `DQSW` of ODDRX4DQ / TSHX4DQ is the primitive's DQSW270 input; `DQSR90` is IDDRX4DQ's.

What Radiant's SDF models, i.e. everything in the tables:

| Cell | Delays | Checks (to clock) |
|---|---|---|
| DQSBUF | ECLKIN -> READCOUT / WRCOUT / WRLVCOUT; RDDIR -> READCOUT; WRDIR -> WRCOUT; WRLVDIR -> WRLVCOUT; SCLK -> DATAVALID | RST to SCLK |
| DDRDLL | CLKIN -> LOCK; RST -> LOCK | none |
| ECLKSYNC | ECLKIN -> ECLKOUT (0) | none |
| ECLKDIV | ECLKIN -> DIVOUT | DIVRST to ECLKIN |
| IOLOGIC:ODDRX4DQ | DQSW -> DOUT; LSROUT -> DOUT | TXDATA, LSROUT, RANK0/1UPDATE to SCLKOUT |
| IOLOGIC:TSHX4DQ | DQSW -> TOUT | TSDATA to SCLKOUT |
| IOLOGIC:IDDRX4DQ:DELAYED | SCLKIN -> RXDATA; LSRIN -> RXDATA | DI, RDPNTR, WRPNTR to DQSR90; LSRIN, ECLK, RANK0/1UPDATE to SCLKIN |
| IOLOGIC:ODDRX4DQS | DQSW -> DOUT; LSROUT -> DOUT | TXDATA, LSROUT to SCLKOUT |
| IOLOGIC:TSHX4DQS | DQSW -> TOUT | TSDATA to SCLKOUT |

The SDF has no arcs for the following, although the design drives every input from a register and
uses every output:
- the DQSBUF's other fabric inputs (READ, RDCLKSEL, PAUSE, READMOVE, RDLOADN, SELCLK, WRMOVE,
  WRLOAD_N, WRLVMOVE, WRLVLOAD_N, RSTSMCNT);
- its other outputs (BTDETECT, BURSTDETECT, DQSWRD, RDPNTR / WRPNTR);
- DDRDLL CODE;
- ECLKSYNC STOP and ECLKDIV SLIP: no checks even where they are driven from registers
  (18-eclk-pins' designs drive every STOP / DIVRST / SLIP; only DIVRST gets one);
- DELAYA / DELAYB's control pins (LOAD_N, MOVE, DIRECTION, COARSE): only their paths to CFLAG, which
  the existing IOLOGIC:DELAY entry has, and CFLAG is unused here.
