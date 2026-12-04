#!/usr/bin/env python3
"""Random-design variants for the string PCIELL attributes: in build r<i> every attribute (2 or more legal
values, from map's own messages) takes a value from a balanced, shuffled sequence, so each register bit can
be matched to the one attribute whose value explains it in all builds. Binary attributes stay at baseline."""
import json, os, random, re
N = 48
base = open("base_netlist.v").read()
legal = json.load(open("enum_legal.json"))
SKIP = {"MODESEL", "GSR", "LINK0_LANE", "LINK1_LANE"}
DP = re.compile(r'(defparam u_pcie\.([A-Z0-9_]+) = )"((?!0b)[^"]*)";')
attrs = [m.group(2) for m in DP.finditer(base) if m.group(2) not in SKIP]
rng = random.Random(20261204)
seq = {}
for a in attrs:
    v = legal[a]; s = [v[i % len(v)] for i in range(N)]; rng.shuffle(s); seq[a] = s
names = []
for i in range(N):
    n = "r%02d" % i
    os.makedirs("%s/b" % n, exist_ok=True)
    open("%s/b/%s.v" % (n, n), "w").write(DP.sub(lambda m: m.group(0) if m.group(2) not in seq else '%s"%s";' % (m.group(1), seq[m.group(2)][i]), base))
    open("%s/b/%s.pdc" % (n, n), "w").write(open("base.pdc").read())
    names.append(n)
json.dump(seq, open("rand_index.json", "w"))
open("list_rand.txt", "w").write("\n".join(names) + "\n")
print(len(attrs), "string attrs in", N, "builds")
