# 180-pcie-ll: LFCPNX hard PCIe link layer (PCIELL) configuration

Maps the configuration of the CertusPro-NX hard PCIe link layer: its register block on the IP bus and the
mode bits in the `PCIE_LL` and `PCS_0`..`PCS_3` tiles. Everything is derived from Radiant 2026.1 builds
(LSE, map, par, `bitgen -ipeval -d -w`; plain bitstreams, no licence feature needed). Nothing
Radiant-generated is committed; the scripts regenerate it.

## Results (written by `write_db.py` and `write_tiles.py`)

- `LFCPNX-100/baseaddr.json`: `PCIE_LL` at `0x3E400000` (abits 17). Link 0 is at `+0x00000`, link 1 at
  `+0x10000`. Registers are 32 bits wide; byte offset 3 of a register is its least significant byte.
- `iptypes/PCIE_LL.ron` (IP type for `IP_PCIE_LL` FASM features), named after the PCIELL attributes:
  - 556 words (8664 bits): the 554 binary attributes, one register bit each, and `LINK0_LANE` /
    `LINK1_LANE`, 4-bit fields at `0x23F0` / `0x123F0`;
  - 918 enums: the string attributes, every option listing all of its bits;
  - `always_on`: the default of every bit in a register whose default is known (530 of 560 registers),
    and otherwise only the bits no attribute drives.
  `GSR` has no effect on the bitstream.
- `tiletypes/PCIE_LL.ron` (`CIB_R0C20`): `MODESEL`. F8B0 is set in every design with a PCIELL, F2/F3/F4
  B0 select the mode:

  | MODESEL | F2 | F3 | F4 |
  |---|---|---|---|
  | 4CH | 1 | | 1 |
  | 2CH | 1 | | |
  | 1CH | | 1 | |
  | 2CH_1CH | 1 | 1 | |
  | 1CH_1CH | | | 1 |
  | NONE | | | |

- `tiletypes/PCS_0.ron`..`PCS_3.ron`: `MODESEL.PCIE` (F29B0). It clears when the lanes are in PCS mode.
  `write_tiles.py` adds it to the files 170-mpcs-serdes writes; re-run it after that fuzzer's `write_db.py`.

- `PMACLKIN_USED` in the same tiles (F20B0): DISABLED (bit set) when the lane's `PMACLKIN` is not driven, in any
  mode. It is its own enum and not part of `MODESEL.PCIE`, so PCIe lanes that do drive the clock decode too.
- `iptypes/PCIE_LL.defaults.json`, `PCS_LANE.defaults.json`, `PCS_QUAD.defaults.json` (`write_defaults.py`):
  the default value of every attribute. prjoxide does not read them.
- Fabric pins (conns of `PCIE_LL` and `PCS_0`..`PCS_3`): see
  [26-pcie-pins](../../../timing/fuzzers/LFCPNX/26-pcie-pins/PINS.md). `write_tiles.py` keeps them;
  170-mpcs-serdes's `write_db.py` does not, so re-run `write_tiles.py` and `infer_pcie_conns.py --write` after it.

## Order of the bus writes

Radiant writes only registers that differ from their default, one 32-bit register per bus write, after the
other IP writes: link 1 descending without its `0xF000` block, then that block, then link 0 descending.
The packer does the same for LFCPNX addresses `0x3E400000`-`0x3E41FFFF`, and leaves out registers equal to
a fully known default. The 30 registers without a known default are written in every build seen.
Flags byte as for the other bus writes (0x10 in Radiant, 0xD0 + CRC here), so file sizes differ slightly.

## Checks

- `packtest.py`: FASM from a build's attribute values -> pack -> PCIe bus writes equal Radiant's in address,
  data and order: 23169 of 23169 writes over 97 builds. These include three random builds kept out of the
  solution (1484 writes).
- Decode -> pack -> decode of four whole designs gives the same FASM.
- LFCPNX, LIFCL and LFD2NX designs without PCIe pack to the same bytes as before the packer change
  (33 designs).
- Simulation and silicon: not tested here. The PCIe mode names and bits follow Radiant's output only.

## Method (paths as used on the build machine)

1. Base design: the MPCS module Radiant's IP generator produces for PCIe x4 (`m_pcie`), edited so that the
   ports that only connect to the PCIELL are brought out (the edit is not included because it quotes the
   generated source), wired to a PCIELL by `gen_top.py`. LSE's netlist of that build is `base_netlist.v`
   and is the source of every variant; only `defparam`s are edited. `base.pdc` holds its constraints.
2. Binary attributes: `mkpat.py` gives every bit a 14-bit code and builds it and its inverse (p00-p13,
   q00-q13), plus all-0 / all-1 (z0 / z1) and the unedited netlist (nl0); `solve_pat.py`.
3. String attributes: `mkleg.py` / `legal.py` read the legal values from map's own error messages;
   `mkrand.py` makes 48 builds with balanced random values; `solve_rand.py` matches each register bit to
   the one attribute that explains it in all builds. `model.py` combines everything and checks it against
   every build, including the MODESEL variants (`m_*`), the lane numbers (`ln*`) and `GSR` (`gsr0`).
4. `write_db.py`, `write_tiles.py`, then `packtest.py`.

`build_xu.sh` builds one variant (Radiant under x86-user emulation on the Mac) and stops the campaign on
any licence message.
