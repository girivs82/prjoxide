#!/usr/bin/env python3
"""Byte-exact test: for each build, FASM from its PCIELL attribute values (IP_PCIE_LL.*) -> prjoxide pack ->
the PCIe bus writes (address, data, order) must equal Radiant's own bitstream. usage: packtest.py BUILD..."""
import os, re, subprocess, sys, tempfile
from buswr import writes
P = os.path.expanduser(os.environ.get("PRJOXIDE", "~/src/radiant-work/target-pcie/release/prjoxide"))
DB = os.path.expanduser(os.environ.get("PRJOXIDE_DB", "~/src/prjoxide-db-pcie"))
ron = open(os.path.join(DB, "LFCPNX/iptypes/PCIE_LL.ron")).read()
words = set(re.findall(r'\n    "([A-Z0-9_]+)": \(\n      bits:', ron)); enums = set(re.findall(r'\n    "([A-Z0-9_]+)": \(\n      options:', ron))
T = tempfile.mkdtemp(); ok = tot = 0; bad = []
for n in sys.argv[1:]:
    bit = "%s/b/%s.bit" % (n, n)
    if not os.path.exists(bit): print("no bitstream:", n); continue
    pv = {m.group(1): m.group(2) for m in re.finditer(r'defparam u_pcie\.([A-Z0-9_]+) = "([^"]*)";', open("%s/b/%s.v" % (n, n)).read())}
    L = ['{ oxide.device="LFCPNX-100" }', '{ oxide.device_variant="" }', '']
    for a, v in sorted(pv.items()):
        if a in words:
            b = v[2:] if v.startswith("0b") else format(int(v), "04b")
            L.append("IP_PCIE_LL.%s[%d:0] = %d'b%s" % (a, len(b) - 1, len(b), b))
        elif a in enums: L.append("IP_PCIE_LL.%s.%s" % (a, v))
        else: assert a in ("MODESEL", "GSR"), a
    open(T + "/t.fasm", "w").write("\n".join(L) + "\n")
    subprocess.run([P, "pack", "--db", DB, T + "/t.fasm", T + "/t.bit"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    R, Q = [[(x[0], x[2], x[3]) for x in writes(f)] for f in (bit, T + "/t.bit")]
    tot += len(R); ok += len(set(R) & set(Q))
    if R != Q: bad.append((n, len(R), len(Q), [(hex(a), d.hex()) for a, c, d in sorted(set(R) ^ set(Q))[:4]]))
print("builds:", len(sys.argv) - 1, "| Radiant register writes reproduced:", ok, "of", tot, "| builds not identical:", len(bad))
for b in bad[:12]: print("  ", b)
