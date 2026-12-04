#!/usr/bin/env python3
"""Solve binary PCIELL attribute bits -> register bits from the pattern builds (p<j>/q<j>, z0/z1, nl0).
Register space: link 0 at 0x3E400000, link 1 at 0x3E410000 (key = address - 0x3E400000).
A byte Radiant does not write is an unknown observation (it is at its default). Each register bit is
matched to the unique attribute-bit code consistent with its observed values; the implied value of the
missing observations is the byte's default, which must be the same in every build that omits it."""
import json, re, sys
from collections import defaultdict, Counter
idx = json.load(open("pat_index.json")); bits = [tuple(b) for b in idx["bits"]]; NB = idx["NB"]
def ip(n):
    d = {}
    for l in open("%s.fasm" % n):
        if l.startswith("IP_UNKNOWN.0x3E4"):
            d[int(l[11:21], 16) - 0x3E400000] = int(l.split("8'h")[1][:2], 16)
    return d
codes = {i + 1: bits[i] for i in range(len(bits))}
obsn = [("p%02d" % j, j, 0) for j in range(NB)] + [("q%02d" % j, j, 1) for j in range(NB)] + [("z0", "Z", 0), ("z1", "Z", 1), ("nl0", "B", 0)]
base_attr = {m.group(1): m.group(2) for m in re.finditer(r'defparam u_pcie\.([A-Z0-9_]+) = "0b([01]+)";', open("base_netlist.v").read())}
def pred(c, j, inv):
    if j == "Z": return inv
    if j == "B":
        a, b = codes[c]; v = base_attr[a]; return int(v[len(v) - 1 - b])
    return ((c >> j) & 1) ^ inv
D = {n: ip(n) for n, _, _ in obsn}
offs = sorted(set().union(*D.values()))
# fast candidate search: the observed p/q pairs give the code bits directly (p_j = q_j ^ 1 when the bit
# follows an attribute bit); polarity from z0
mapping, const, ambig, nomatch = {}, {}, [], []
default_bits = defaultdict(dict)
for o in offs:
    for b in range(8):
        obs = [(j, inv, (D[n][o] >> b) & 1) for n, j, inv in obsn if o in D[n]]
        vals = {v for _, _, v in obs}
        cands = []
        for pol in (0, 1):
            # reconstruct the code from p/q observations, then verify against all observations
            c = 0; ok = True
            for j in range(NB):
                pv = [v ^ pol ^ inv for jj, inv, v in obs if jj == j]
                if not pv: ok = False; break
                if len(set(pv)) > 1: ok = False; break
                c |= pv[0] << j
            if ok and c in codes and all(pred(c, j, inv) ^ pol == v for j, inv, v in obs):
                cands.append((c, pol))
        if not cands and len(vals) == 1:
            const[(o, b)] = vals.pop(); continue
        if len(cands) == 1:
            c, pol = cands[0]
            mapping.setdefault(codes[c], []).append((o, b, bool(pol)))
            for n, j, inv in obsn:
                if o not in D[n]:
                    default_bits[(o, b)].setdefault(pred(c, j, inv) ^ pol, []).append(n)
        elif not cands:
            nomatch.append((o, b, obs))
        else:
            ambig.append((o, b, len(cands)))
bad_default = [k for k, v in default_bits.items() if len(v) > 1]
unmapped = [bt for bt in bits if bt not in mapping]
json.dump(dict(mapping={"%s[%d]" % k: v for k, v in mapping.items()},
               const={"%d.%d" % k: v for k, v in const.items()},
               defaults={"%d.%d" % k: list(v.keys())[0] for k, v in default_bits.items() if len(v) == 1},
               unmapped=["%s[%d]" % u for u in unmapped], ambig=ambig,
               nomatch=[(o, b, [(n, v) for (n, _, _), (_, _, v) in zip(obsn, obs)]) for o, b, obs in nomatch]),
          open("pat_solution.json", "w"), indent=0)
print("attr bits mapped:", len(mapping), "of", len(bits), "| reg bits const:", len(const),
      "ambiguous:", len(ambig), "nomatch:", len(nomatch), "| inconsistent defaults:", len(bad_default))
print("attr bits -> >1 reg bit:", sum(len(v) > 1 for v in mapping.values()))
print("unmapped attrs:", Counter(u[0] for u in unmapped).most_common(40))
