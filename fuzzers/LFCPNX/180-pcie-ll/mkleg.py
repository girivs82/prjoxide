#!/usr/bin/env python3
"""leg: every string attribute except MODESEL set to an invalid value, so map lists the legal ones."""
import os, re
s = open("base_netlist.v").read()
DP = re.compile(r'(defparam u_pcie\.([A-Z0-9_]+) = )"((?!0b)[^"]*)";')
s = DP.sub(lambda m: m.group(0) if m.group(2) == "MODESEL" else m.group(1) + '"ZZQ_INVALID";', s)
os.makedirs("leg/b", exist_ok=True)
open("leg/b/leg.v", "w").write(s); open("leg/b/leg.pdc", "w").write(open("base.pdc").read())
