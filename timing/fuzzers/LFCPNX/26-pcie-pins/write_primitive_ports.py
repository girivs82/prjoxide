#!/usr/bin/env python3
"""LFCPNX/primitive_ports.json: how the ports of PCIELL, PCSX4 and PCSREFMUX relate to the database's pins, from the port
lists of Radiant's simulation wrappers and the database (conns, fixed_pairs.json). Every port must fall in one class.
usage: write_primitive_ports.py DBDIR [RADIANT_SIM_DIR]"""
import json, os, re, sys
DB = os.path.join(sys.argv[1], "LFCPNX")
SIM = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/lscc/radiant/2026.1/cae_library/simulation/verilog/lfcpnx")
def prim(n):
    """{port: (direction, width or None)}, {(port, bit or None): core pin}"""
    t = re.sub(r"\(\*.*?\*\)|//[^\n]*", "", open(os.path.join(SIM, n + ".v")).read(), flags=re.S); t = t[re.search(r"\bmodule\s+%s\b" % n, t).start():]
    ports = {p: (d, w and tuple(int(x) for x in re.findall(r"\d+", w))) for d, w, p in re.findall(r"^\s*(input|output)\s*(\[[^\]]+\])?\s*(\w+)\s*;", t, re.M)}
    pins = {(p, int(b) if b else None): c for c, p, b in re.findall(r"\.(\w+)\s*\(\s*(\w+)\s*(?:\[(\d+)\])?\s*\)", t) if p in ports}
    return ports, pins
def wired():
    """core pins with a fabric wire or a hard-wired partner"""
    w = {"PCIELL": set(), "PCSX4": set(), "PCSREFMUX": set()}
    for tt in ["PCIE_LL"] + ["PCS_%d" % k for k in range(4)]:
        s = open(os.path.join(DB, "tiletypes", tt + ".ron")).read(); s = s[s.index("\n  conns: {"):]
        for p, core, k in re.findall(r'"J(\w+?)_(PCIELL_CORE_PCIELL|PCS_CORE_PCS|PCSREFMUX8_CORE_PCSREFMUX)(\d)"', s):
            if core.startswith("PCIELL"): w["PCIELL"].add(p)
            elif core.startswith("PCSREF"): w["PCSREFMUX"].add(p)
            else: w["PCSX4"] |= {"CH%s_%s" % (k, p)} | ({p} if k == "0" else set())
    for k, l in json.load(open(os.path.join(DB, "fixed_pairs.json"))).items():
        if k[0] == "_": continue
        for x in l:
            w["PCIELL" if k == "PCIELL_CORE" else "PCSX4"].add(x["pin"])
            w["PCSREFMUX" if x["to"] == "PCSREFMUX8_CORE" else "PCSX4"].add(x["to_pin"])
    return w
def fold(names):     # CH0_X..CH3_X -> CH<k>_X; anything on fewer lanes stays explicit
    s = set(names); out = []
    for n in names:
        m = re.match(r"CH([0-3])_(.*)", n)
        if m and all("CH%d_%s" % (k, m.group(2)) in s for k in range(4)): n = "CH<k>_" + m.group(2)
        if n not in out: out.append(n)
    return sorted(out)
PADS = re.compile(r"^(CH\d_SD(RX|TX)[PN]|CH\d_SD(REXT|REFRET)|SDQ_REFCLK[PN])$")
# inputs without fabric connection that the PCIe PHY wrapper ties to 0 (Radiant's netlist has AUXCLK at 1)
OPEN = {"CH<k>_AUXCLK": dict(ip_value=0, netlist_value=1), "CH<k>_PIPE_L1PMSSEN_LL": dict(ip_value=0),
        "TX_LALIGN_IN_UP": dict(ip_value=0), "TX_LALIGN_IN_DOWN": dict(ip_value=0)}
W, out = wired(), {"_comment": "Ports of Radiant's LFCPNX PCIe primitives against this database's pins. Port bit i of a bus is pin <NAME><i>, or <NAME><i + bus_offset>; "
    "CH<k>_ stands for lanes 0-3, and a PCSX4 name without it is quad level. pads: dedicated pads, connect them to top-level pins (no fabric routing). "
    "open_ok: inputs with no fabric connection, with the value Radiant's PCIe wrapper gives them; leave them open. unmapped_outputs: no wire is known "
    "(unused in a PCIe x4 design), so they cannot be routed. port_map: ports whose pin has another name."}
for name in ("PCIELL", "PCSX4", "PCSREFMUX"):
    ports, pins = prim(name); off, un_o, un_i, pads, ren = {}, [], [], [], {}
    for (p, b), c in pins.items():
        if b is not None and re.match(re.escape(p) + r"\d+$", c):
            o = int(c[len(p):]) - b
            if o: assert off.setdefault(p, o) == o, p
        elif c != p and b is None or b is not None: ren[p if b is None else "%s[%d]" % (p, b)] = c
        if c in W[name]: continue
        lbl = p
        if PADS.match(p): pads.append(p)
        elif ports[p][0] == "output": un_o.append((p, b))
        else: un_i.append(p)
    bits = {}
    for p, b in un_o: bits.setdefault(p, []).append(b)
    full = lambda p: None in bits[p] or len(bits[p]) == abs(ports[p][1][0] - ports[p][1][1]) + 1
    uo = fold([p for p in bits if full(p)]) + sorted("%s[%d]" % (p, b) for p in bits if not full(p) for b in bits[p])
    ui = fold(un_i); e = {}
    if name == "PCSX4":
        assert set(ui) == set(OPEN), (set(ui) ^ set(OPEN)); e["open_ok"] = {k: OPEN[k] for k in sorted(OPEN)}; e["pads"] = {k: ports[k.replace("<k>", "0")][0] for k in fold(pads)}
    if name == "PCSREFMUX":
        e.update(parameters=[], core="PCSREFMUX8_CORE", quad0_prefix="Q0", ports={p: d if not w else "%s [%d:%d]" % ((d,) + w) for p, (d, w) in ports.items()},
                 fixed={"CLKOUT": "PCSX4 ALTCLKIN"}, unmapped_inputs=ui)
        assert set(ui) == {"DIFFIOCLK0", "DIFFIOCLK1", "PLLCLK0", "PLLCLK1"}, ui
    if name == "PCIELL": assert not ui, ui
    e["bus_offset"] = {}
    for p, o in off.items(): e["bus_offset"][re.sub(r"^CH\d_", "CH<k>_", p)] = o
    if ren: e["port_map"] = ren
    e["unmapped_outputs"] = uo; out[name] = e
open(os.path.join(DB, "primitive_ports.json"), "w").write(json.dumps(out, indent=1) + "\n")
for n in ("PCIELL", "PCSX4", "PCSREFMUX"): print(n, {k: (v if len(str(v)) < 160 else len(v)) for k, v in out[n].items()})
