#!/usr/bin/env python3
"""Bit-pattern variants of the base netlist for the binary PCIELL attributes: attribute bit i (global
index over all "0b..." defparams, LSB = bit 0) gets code i+1 (NB bits); variant p<j> sets bit i to bit j
of its code, q<j> to the inverse; z0/z1 set every bit to 0/1; nl0 is the unedited netlist."""
import json, os, re
base = open("base_netlist.v").read()
DP = re.compile(r'(defparam u_pcie\.([A-Z0-9_]+) = )"0b([01]+)";')
EXCL = set(open("exclude.txt").read().split()) if os.path.exists("exclude.txt") else set()
attrs = [(m.group(2), len(m.group(3)), m.group(3)) for m in DP.finditer(base) if m.group(2) not in EXCL]
bits = [(a, b) for a, w, v in attrs for b in range(w)]
NB = 1
while len(bits) + 1 >= (1 << NB): NB += 1
json.dump(dict(attrs=attrs, bits=bits, NB=NB, excluded=sorted(EXCL)), open("pat_index.json", "w"))
code = {bits[i]: i + 1 for i in range(len(bits))}
def variant(f):
    def rep(m):
        a, v = m.group(2), m.group(3)
        if a in EXCL: return m.group(0)
        w = len(v)
        return '%s"0b%s";' % (m.group(1), "".join(str(f(code[(a, w - 1 - k)])) for k in range(w)))
    return DP.sub(rep, base)
names = []
def emit(n, text):
    os.makedirs("%s/b" % n, exist_ok=True)
    open("%s/b/%s.v" % (n, n), "w").write(text)
    open("%s/b/%s.pdc" % (n, n), "w").write(open("base.pdc").read())
    names.append(n)
emit("nl0", base)
for j in range(NB):
    for inv, tag in ((0, "p"), (1, "q")):
        emit("%s%02d" % (tag, j), variant(lambda c, j=j, inv=inv: ((c >> j) & 1) ^ inv))
emit("z0", variant(lambda c: 0)); emit("z1", variant(lambda c: 1))
open("list_pat.txt", "w").write("\n".join(names) + "\n")
print(len(attrs), "binary attrs,", len(bits), "bits, NB", NB, ",", len(names), "variants")
