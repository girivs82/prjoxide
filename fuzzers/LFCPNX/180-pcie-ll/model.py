"""Complete PCIELL register model from the solutions: bits[(byte offset, bit)] = ('w', attr, i) | ('e', attr, {value: bit}) | ('c', v).
Word defaults come from builds in which Radiant omits the word (= it is at its default)."""
import json, os, re, glob
from collections import defaultdict
base = {m.group(1): m.group(2) for m in re.finditer(r'defparam u_pcie\.([A-Z0-9_]+) = "([^"]*)";', open("base_netlist.v").read())}
pat = json.load(open("pat_solution.json")); rnd = json.load(open("rand_solution.json")); legal = json.load(open("enum_legal.json"))
seq = json.load(open("rand_index.json")); rn = open("list_rand.txt").read().split()
def ip(n):
    d = {}
    for l in open(n + ".fasm"):
        if l.startswith("IP_UNKNOWN.0x3E4"): d[int(l[11:21], 16) - 0x3E400000] = int(l.split("8'h")[1][:2], 16)
    return d
builds = ["nl0", "z0", "z1"] + ["%s%02d" % (t, j) for t in "pq" for j in range(14)] + rn + ["ln%d" % k for k in range(4)] + ["m_none", "m_2ch", "m_1ch", "m_2ch_1ch", "m_1ch_1ch", "gsr0"]
IP = {n: ip(n) for n in builds}
def params(n): return {m.group(1): m.group(2) for m in re.finditer(r'defparam u_pcie\.([A-Z0-9_]+) = "([^"]*)";', open("%s/b/%s.v" % (n, n)).read())}
PV = {n: params(n) for n in builds}
bits = {}
for k, v in pat["mapping"].items():
    a, i = re.match(r"(\w+)\[(\d+)\]", k).groups(); o, b, inv = v[0]; assert not inv; bits[(o, b)] = ("w", a, int(i))
for a, l in rnd["attrs"].items():
    for o, b, m in l: bits[(o, b)] = ("e", a, {k: x for k, x in m.items()})
for k, v in rnd["const"].items(): bits[tuple(map(int, k.split(".")))] = ("c", v)
# words holding a single string attribute: value written per option, '-' (omitted) = the remaining code
W = {}
for o, b, c, k in rnd["ambig"]: W.setdefault(o // 4 * 4, (c[0], set()))[1].add((o, b))
FIELD = {}   # (word & 0xFFFF) -> (lsb, width) where the single bit is not bit 0 and every written value is 0
for w in (0x408C,): FIELD[w] = (12, 1)
for w, (a, amb) in W.items():
    vals = {}
    for n in rn:
        if w in IP[n]: vals[PV[n][a]] = int.from_bytes(bytes(IP[n][w + j] for j in range(4)), "big")
    mask = 0
    known = {bt for bt in bits if bt[0] // 4 * 4 == w}
    for v in vals.values(): mask |= v
    for o, b in known: mask &= ~(1 << ((3 - o % 4) * 8 + b))
    lsb, wd = FIELD.get(w & 0xFFFF, (0, max(1, (mask.bit_length()))))
    if len(legal[a]) == 2 and mask: lsb = (mask & -mask).bit_length() - 1; wd = 1
    used = {(v >> lsb) & ((1 << wd) - 1) for v in vals.values()}
    free = [x for x in range(1 << wd) if x not in used]
    miss = [x for x in legal[a] if x not in vals]
    assert len(miss) == 1 and free and (len(free) == 1 or (w & 0xFFFF == 0x215C and free[0] == 0)), (hex(w), a, vals, wd, free, miss)  # 0x215C: guide reset 0
    code = {k: (v >> lsb) & ((1 << wd) - 1) for k, v in vals.items()}; code[miss[0]] = free[0]
    for o, b in amb:
        p = (3 - o % 4) * 8 + b
        bits[(o, b)] = ("e", a, {k: (c >> (p - lsb)) & 1 for k, c in code.items()}) if lsb <= p < lsb + wd else ("c", 0)
# lane numbers: 4-bit fields, values 0..15
for L in (0, 1):
    for o in range(0x23F0 + L * 0x10000, 0x23F4 + L * 0x10000):
        for b in range(8):
            if o % 4 == 3 and b < 4: bits[(o, b)] = ("l", "LINK%d_LANE" % L, b)
            else: bits.setdefault((o, b), ("c", 0))
def val(d, P):
    k = d[0]
    if k == "c": return d[1]
    if k == "e": return d[2][P[d[1]]]
    if k == "l": return (int(P[d[1]]) >> d[2]) & 1
    s = P[d[1]]; return int(s[len(s) - 1 - d[2]])
words = sorted({o // 4 * 4 for o, _ in bits})
def predict(P): 
    return {w: sum(val(bits[(w + j, b)], P) << ((3 - j) * 8 + b) for j in range(4) for b in range(8) if (w + j, b) in bits) for w in words}
if __name__ == "__main__":
    incomplete = [hex(w) for w in words if any((w + j, b) not in bits for j in range(4) for b in range(8))]
    bad = 0; dflt = defaultdict(set); nw = 0
    seen = defaultdict(set)
    for n in builds:
        pr = predict(PV[n])
        for w in words:
            if w in IP[n]:
                nw += 1; r = int.from_bytes(bytes(IP[n][w + j] for j in range(4)), "big"); seen[w].add(r)
                if r != pr[w]: bad += 1; bad < 8 and print("MISMATCH", n, hex(w), hex(r), hex(pr[w]))
            else: dflt[w].add(pr[w])
        extra = {o // 4 * 4 for o in IP[n]} - set(words)
        if extra: print("unmodelled words", n, [hex(x) for x in extra][:4])
    multi = {hex(w): [hex(x) for x in v] for w, v in dflt.items() if len(v) > 1}
    wr = [w for w in words if dflt.get(w) and dflt[w] & seen[w]]
    print("builds", len(builds), "| words", len(words), "| incomplete words", incomplete[:5], "| Radiant words checked", nw, "| mismatches", bad)
    print("words whose default is inconsistent:", len(multi), list(multi.items())[:5], "| written although default:", [hex(w) for w in wr][:8])
    print("words with unknown default:", [hex(w) for w in words if not dflt.get(w)])
