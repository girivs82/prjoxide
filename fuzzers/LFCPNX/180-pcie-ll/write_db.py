#!/usr/bin/env python3
"""Write the LFCPNX PCIe link layer (PCIELL) database from the solved register model (model.py):
  LFCPNX/iptypes/PCIE_LL.ron and the PCIE_LL region in LFCPNX-100/baseaddr.json (tile bits: write_tiles.py).
always_on: for a register with a known default, every bit's default value (the packer leaves out
registers that equal it); for a register Radiant always writes, only the bits no attribute drives."""
import json, os, sys
import model as M
DB = sys.argv[1]
dflt = {}
for n in M.builds:
    pr = M.predict(M.PV[n])
    for w in M.words:
        if w not in M.IP[n]: dflt[w] = pr[w]
def cb(o, b, v): return "(frame:%d,bit:%d,invert:%s,)" % (o, b, "false" if v else "true")
words, enums, always = {}, {}, []
for (o, b), d in sorted(M.bits.items()):
    w = o // 4 * 4; p = (3 - o % 4) * 8 + b
    if d[0] in "wl": words.setdefault(d[1], {})[d[2]] = (o, b)
    elif d[0] == "e":
        for v, x in d[2].items(): enums.setdefault(d[1], {}).setdefault(v, []).append(cb(o, b, x))
    if w in dflt: always.append(cb(o, b, (dflt[w] >> p) & 1))
    elif d[0] == "c": always.append(cb(o, b, d[1]))
for a in enums: assert set(enums[a]) == set(M.legal[a]), a
L = ["(", "  pips: {},", "  words: {"]
for a in sorted(words):
    L += ['    "%s": (' % a, "      bits: ["] + ["        [%s]," % cb(*words[a][i], 1) for i in range(len(words[a]))] + ["      ],", "    ),"]
L += ["  },", "  enums: {"]
for a in sorted(enums):
    L += ['    "%s": (' % a, "      options: {"] + ['        "%s": [%s],' % (v, ",".join(enums[a][v])) for v in sorted(enums[a])] + ["      },", "    ),"]
L += ["  },", "  conns: {},", "  always_on: ["] + ["    %s," % x for x in always] + ["  ],", ")"]
open(os.path.join(DB, "LFCPNX/iptypes/PCIE_LL.ron"), "w").write("\n".join(L) + "\n")
print("PCIE_LL: %d words (%d bits), %d enums, %d always_on bits, %d registers (%d with known default)" % (len(words), sum(map(len, words.values())), len(enums), len(always), len(M.words), len(dflt)))
ba = os.path.join(DB, "LFCPNX/LFCPNX-100/baseaddr.json"); j = json.load(open(ba))
j["regions"]["PCIE_LL"] = {"addr": 0x3E400000, "abits": 17}
open(ba, "w").write(json.dumps(j, indent=4, sort_keys=True) + "\n")
