#!/usr/bin/env python3
"""Attribute defaults of the PCIe / SERDES register blocks, for designs that only give the attributes they change:
LFCPNX/iptypes/<TYPE>.defaults.json = {attribute: value}, words as sized hex, enums as the option name.
  PCIE_LL     every attribute in PCIE_LL.ron (PCIELL primitive defaults)
  PCS_LANE    every attribute in PCS_LANE.ron (PCSX1 defaults; a PCSX4 lane's CH<k>_<name> is <name>)
  PCS_QUAD    attributes that set PCS_<n> tile bits, not lane registers (PCSX1 defaults; see 170's README)
  PCSX2, PCSX4  parameters whose default differs from PCS_LANE / PCS_QUAD, under the primitive's own names
Only the values are taken from Radiant's simulation models; prjoxide itself does not read these files.
usage: write_defaults.py DBDIR [RADIANT_SIM_DIR]   (default cae_library/simulation/verilog/lfcpnx)"""
import json, os, re, sys
IT = os.path.join(sys.argv[1], "LFCPNX", "iptypes")
SIM = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/lscc/radiant/2026.1/cae_library/simulation/verilog/lfcpnx")
def params(n): return dict(re.findall(r'parameter\s+(\w+)\s*=\s*"([^"]*)"', open(os.path.join(SIM, n + ".v")).read()))
def ron(n):
    s = open(os.path.join(IT, n + ".ron")).read(); words, enums = {}, {}
    for m in re.finditer(r'\n    "(\w+)": \(\n      bits: \[\n(.*?)\n      \],', s, re.S): words[m.group(1)] = len(re.findall(r'^        \[', m.group(2), re.M))
    for m in re.finditer(r'\n    "(\w+)": \(\n      options: \{(.*?)\n      \},', s, re.S): enums[m.group(1)] = re.findall(r'"([^"]+)": \[', m.group(2))
    return words, enums
def hexv(v, w):     # "0b..." or a decimal number
    x = int(v, 2) if v.startswith("0b") else int(v)
    assert x < 1 << w, (v, w); return "%d'h%0*X" % (w, (w + 3) // 4, x)
def emit(name, vals):
    open(os.path.join(IT, name + ".defaults.json"), "w").write(json.dumps(vals, indent=1, sort_keys=True) + "\n"); print(name, len(vals))
for typ, prim in (("PCIE_LL", "PCIELL"), ("PCS_LANE", "PCSX1")):
    words, enums = ron(typ); p = params(prim); out = {}
    for a, w in words.items(): out[a] = hexv(p[a], w)
    for a, opts in enums.items(): assert p[a] in opts, (a, p[a]); out[a] = p[a]
    emit(typ, out)
p1 = params("PCSX1")
assert p1["TX_BOND_MODE"] == p1["RX_BOND_MODE"]
q = {a: p1[a] for a in ("PIPE_LN2LK", "PWDN_N", "IDDQ_PCS", "LANE_EN", "MODESEL", "PHY_MODE")}
q["BOND_MODE"] = hexv(p1["TX_BOND_MODE"], 5)
emit("PCS_QUAD", q)
# PCSX2 / PCSX4: only what differs from the two files above, with the primitive's own (CH<k>_) parameter names
for prim in ("PCSX2", "PCSX4"):
    d = {}
    for a, v in params(prim).items():
        b = re.sub(r"^CH\d_", "", a)
        if p1.get(b, v) == v: continue
        assert b in out or b in q, a
        d[a] = hexv(v, int(out[b].split("'")[0])) if b in out and "'" in out[b] else v
    emit(prim, d)
