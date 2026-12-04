#!/usr/bin/env python3
"""String PCIELL attributes -> register bits from the random-design builds r<i> (see mkrand.py).
A register bit belongs to the attribute whose value alone explains it in every r build and at baseline
(nl0 and the binary-attribute pattern builds). An unwritten byte is at its default, the same in all builds."""
import json, os, re
from collections import defaultdict
seq = json.load(open("rand_index.json")); names = open("list_rand.txt").read().split()
legal = json.load(open("enum_legal.json"))
base = {m.group(1): m.group(2) for m in re.finditer(r'defparam u_pcie\.([A-Z0-9_]+) = "((?!0b)[^"]*)";', open("base_netlist.v").read())}
def ip(n):
    d = {}
    for l in open(n + ".fasm"):
        if l.startswith("IP_UNKNOWN.0x3E4"): d[int(l[11:21], 16) - 0x3E400000] = int(l.split("8'h")[1][:2], 16)
    return d
R = [(i, ip(n)) for i, n in enumerate(names) if os.path.exists(n + ".fasm")]
pat = json.load(open("pat_solution.json"))
word = {(x[0], x[1]) for v in pat["mapping"].values() for x in v}
B = [ip(n) for n in ["nl0", "z0", "z1"] + ["%s%02d" % (t, j) for t in "pq" for j in range(14)]]
offs = sorted(set().union(*[set(d) for _, d in R], *[set(d) for d in B]))
res, const, nomatch, ambig, wordhit = defaultdict(list), {}, [], [], []
defaults = {}
for o in offs:
    for b in range(8):
        robs = [(i, ((d[o] >> b) & 1) if o in d else None) for i, d in R]
        if (o, b) in word:
            if len({v for _, v in robs if v is not None}) > 1: wordhit.append((o, b))
            continue
        bobs = {((d[o] >> b) & 1) for d in B if o in d}
        cands = []; consts = []
        if len(bobs) > 1: nomatch.append((o, b, "baseline varies")); continue
        unk = any(v is None for _, v in robs) or any(o not in d for d in B)
        for dflt in ((0, 1) if unk else (0,)):
            obs = [(i, dflt if v is None else v) for i, v in robs]
            bv = set(bobs) | ({dflt} if any(o not in d for d in B) else set())
            if len(bv) > 1: continue
            bv = bv.pop()
            if all(v == bv for _, v in obs): consts.append(bv); continue
            for a, s in seq.items():
                m = {base[a]: bv}
                if all(m.setdefault(s[i], v) == v for i, v in obs): cands.append((a, m, dflt))
        if len(cands) == 1 and not consts:
            a, m, dflt = cands[0]; res[a].append((o, b, m)); defaults[(o, b)] = dflt if unk else None
        elif not cands and consts: const[(o, b)] = consts[0] if len(set(consts)) == 1 else None
        elif not cands: nomatch.append((o, b, "none"))
        else: ambig.append((o, b, sorted({c[0] for c in cands}), bool(consts)))
json.dump(dict(attrs={a: v for a, v in res.items()}, const={"%d.%d" % k: v for k, v in const.items()},
               nomatch=nomatch, ambig=ambig, wordhit=wordhit), open("rand_solution.json", "w"), indent=0)
missing = [a for a in seq if a not in res]
incomplete = [a for a, v in res.items() if any(set(legal[a]) - set(m) for _, _, m in v)]
print("r builds:", len(R), "| attrs mapped:", len(res), "of", len(seq), "| reg bits:", sum(map(len, res.values())),
      "| const:", len(const), "| ambiguous:", len(ambig), "| no match:", len(nomatch), "| word bits that vary:", len(wordhit))
print("values not seen:", incomplete[:5], "| attrs without register effect (%d):" % len(missing), missing[:30])
print("nomatch:", nomatch[:12]); print("ambig:", ambig[:6])
