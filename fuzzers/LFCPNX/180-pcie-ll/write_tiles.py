#!/usr/bin/env python3
"""PCIe tile bits: the new tile type PCIE_LL (CIB_R0C20), and the PCIE option of MODESEL in PCS_0..PCS_3 (the
files 170-mpcs-serdes writes; re-run this after its write_db.py). Re-running is a no-op. usage: write_tiles.py DBDIR"""
import os, re, sys
TT = os.path.join(sys.argv[1], "LFCPNX", "tiletypes")
def bits(l): return "".join("\n          (\n            frame: %d,\n            bit: 0,\n            invert: %s,\n          )," % (f, "false" if v else "true") for f, v in l)
def enum(name, opts):
    return '    "%s": (\n      options: {\n' % name + "".join('        "%s": [%s\n        ],\n' % (o, bits(b)) for o, b in sorted(opts.items())) + "      },\n    ),\n"
# F8 is set in every design with a PCIELL; F2/F3/F4 follow MODESEL
MS = {"4CH": (2, 4), "2CH": (2,), "1CH": (3,), "2CH_1CH": (2, 3), "1CH_1CH": (4,), "NONE": ()}
opts = {m: [(f, f == 8 or f in s) for f in (2, 3, 4, 8)] for m, s in MS.items()}
open(os.path.join(TT, "PCIE_LL.ron"), "w").write("(\n  pips: {},\n  words: {},\n  enums: {\n" + enum("MODESEL", opts) + "  },\n  conns: {},\n)\n")
for n in range(4):
    fn = os.path.join(TT, "PCS_%d.ron" % n); t = open(fn).read()
    if '"PCIE": [' in t: print("PCS_%d present" % n); continue
    if '"MODESEL": (' in t:    # lanes 2/3: PCS and PCS10GE are already there
        t2 = re.sub(r'("MODESEL": \(\n      options: \{\n)', lambda m: m.group(1) + '        "PCIE": [%s\n        ],\n' % bits([(29, 1)]), t, count=1)
    else:
        t2 = re.sub(r"\n  enums: \{\n", lambda m: m.group(0) + enum("MODESEL", {"PCIE": [(29, 1)], "PCS": []}), t, count=1)
    assert t2 != t, n; open(fn, "w").write(t2); print("PCS_%d added" % n)
