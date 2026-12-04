#!/usr/bin/env python3
"""
Infer the fixed connections between CIB wires and the fabric pins of the LFCPNX PCIe link layer
(PCIELL, site PCIELL_CORE_R1C11, tile CIB_R0C20:PCIE_LL) and of the PCS (PCSX4, site PCS_CORE_R1C2,
tiles PCS_0..PCS_3), from the Radiant-routed designs of timing/fuzzers/LFCPNX/26-pcie-pins.
Method as infer_adc_conns.py: a pin's candidates are the CIB wires its register's routed net reaches
(inputs) or starts from (outputs); they are intersected over all designs. A pin is written only when one
wire is left and at least MIN_ARCS arcs agree. With --vote, a pin whose intersection is empty or ambiguous
gets the wire that at least VOTE_SHARE of its arcs offer.

Pin wires are local to the tile, as in LIFCL's PCIE tile type:
  PCIELL pin P          J<P>_PCIELL_CORE_PCIELL0   in PCIE_LL
  PCSX4 pin CH<k>_P     J<P>_PCS_CORE_PCS<k>       in PCS_<k> (P as named on PCSX1)
  PCSX4 pin P           J<P>_PCS_CORE_PCS0         in PCS_0
Arcs between the PCIELL and the PCS are fixed wiring and are reported as "fixed pairs".

Usage: infer_pcie_conns.py <out.json> <work dir with design_N.*> [--write] [--vote] [--clkoff=<clkoff.json>]
clkoff.json: {clock pin: [index of a design (from run 14) where it was off]}, as gen2 wrote it. With --write it also
records the pins Radiant ties to 0 (from design 1's SDF) in LFCPNX/tied_inputs.json.
(PYTHONPATH with util/common, util/fuzz, timing/util and this directory; PRJOXIDE_DB for the database)
"""
import glob
import json
import re
import sys
from collections import defaultdict
from os import path

import extract_route_cram as E
import infer_block_conns as B
from parse_sdf import parse_sdf_file

SITE = {"PCIELL_CORE": ("PCIE_LL",), "PCS_CORE": ("PCS_0",)}
SITE_RE = re.compile(r'^(PCIELL_CORE|PCS_CORE)_\1_R\d+C\d+$|^(PCIELL_CORE|PCS_CORE)_R\d+C\d+$')
MIN_ARCS = 10
# quad / test pins that only the last three designs (PCS_TIES=1, SCAN_PINS=1) drive from a register of their own
FEW_ARCS = {"SCAN_CLK": 3, "SCAN_RST": 3, "ALTCLK_SEL": 3, "ACTMD": 3}
VOTE_SHARE = 0.75
# The quad's reference clock mux (PCSREFMUX8): Radiant drives its four pins from one constant-0 net, which in every
# design reaches exactly these R1C9 inputs. JCLK0 is Q0CLK; the order of the other three is not known (same net).
REFMUX = [(p, "J%s_PCSREFMUX8_CORE_PCSREFMUX0" % p, "S1E7:" + w) for p, w in (("Q0CLK", "JCLK0"),
    ("Q0CLKSEL0", "JCIBMUXOUTA0"), ("Q0CLKSEL1", "JCIBMUXOUTA1"), ("Q0DIFFIOCLKSEL", "JCIBMUXOUTA2"))]
CLOCK_PIN = re.compile(r'CLK|CKUSR|CK250|LMMICLK')   # clocks: no SDF data arc, read from the routing


def pin_wire(site, pin):
    """(tile type, local wire name, lane) of a block pin."""
    if site == "PCIELL_CORE":
        return "PCIE_LL", "J{}_PCIELL_CORE_PCIELL0".format(pin)
    m = re.match(r'^CH([0-3])_(.*)$', pin)
    k, p = (m.group(1), m.group(2)) if m else ("0", pin)
    return "PCS_" + k, "J{}_PCS_CORE_PCS{}".format(p, k)


PIN_WIRE = re.compile(r"_(PCIELL_CORE_PCIELL0|PCS_CORE_PCS\d|PCSREFMUX8_CORE_PCSREFMUX0)$")


def drv(routing, k):
    """Drivers of a wire, without the database's own pin connections (if already written): they end a trace."""
    return [s_ for s_ in routing.drivers(k) if not (s_[0] == "W" and isinstance(s_[3], str) and PIN_WIRE.search(s_[3]))]


def clock_conns(dev, work, offs):
    """Clock pins have no SDF data arc. They are told apart by leaving a different subset of them off (CLK_OFF of
    gen_pcie_pins.py) in each design: a pin's wire is the one row-1 CIB clock wire that is on the design's clock
    net in exactly the designs where the pin was driven. offs: {design: set of clock pins that were off}.
    PCIELL clocks and lane k's PCS clocks (one wire per lane, same offset) are found separately."""
    nets = {}
    for i in offs:
        fasm = path.join(work, "design_%s.fasm" % i)
        if not path.exists(fasm):
            continue
        w = {}
        for line in open(fasm):
            m = re.match(r'^CIB_R1C(\d+)__\w+\.PIP\.(JCLK\d)\.BRANCH__(HPBX\d+)$', line.strip())
            if m:
                w[(int(m.group(1)), m.group(2))] = m.group(3)
        # the lanes' LMMICLK (JCLK1 of the PCS tiles) is always on the design's clock; a clock net's branch number
        # can differ between the left and right part of the row, so each part has its own reference
        nets[i] = (w, w.get((11, "JCLK1")), w.get((40, "JCLK1")))
    on = {i: {k for k, n in w.items() if n == (left if k[0] < 30 else right)} for i, (w, left, right) in nets.items()}
    wires = set().union(*on.values()) if on else set()
    out = {}
    for pin in sorted(set().union(*offs.values()) if offs else ()):
        want = {i: pin not in offs[i] for i in on}
        out[pin] = sorted(w for w in wires if all((w in on[i]) == want[i] for i in on))
    return out, len(on)


def write_tied(work, result, clocks, dev):
    """Pins Radiant's PCIe wrapper ties to constant 0 (the GND LUTs of design 1), with the wire that must be driven."""
    sdf = open(path.join(work, "design_1_9.sdf")).read()
    src = {}
    for tt, l in result.items():
        for to, frm, pin, dr in l:
            if dr == "in":
                src["PCIELL_CORE" if tt == "PCIE_LL" else "PCS_CORE", pin] = (tt, to, frm)
    for tt, to, frm in clocks:
        m = re.match(r"^J(.*)_PCS_CORE_PCS(\d)$", to)
        if m:
            src["PCS_CORE", "CH%s_%s" % (m.group(2), m.group(1))] = (tt, to, frm)
        m = re.match(r"^J(.*)_PCIELL_CORE_PCIELL0$", to)
        if m:
            src["PCIELL_CORE", m.group(1)] = (tt, to, frm)
    for pin, to, frm in REFMUX:
        src["PCSREFMUX8_CORE", pin] = ("PCS_0", to, frm)
    tied = defaultdict(dict)
    for a, b in re.findall(r"\(INTERCONNECT\s+(\S+)\s+(\S+)\s", sdf):
        a, b = a.replace("\\", ""), b.replace("\\", "")
        if a.startswith("GND_for") or "PCSREFMUX8" in b:
            core = "PCSREFMUX8_CORE" if "PCSREFMUX8" in b else "PCIELL_CORE" if "PCIELL_inst" in b else "PCS_CORE"
            pin = b.rsplit("/", 1)[1]
            if (core, pin) in src:
                tt, to, frm = src[core, pin]
                tied[core][pin] = dict(value=0, pin_wire=to, tile=tt, driven_from=frm)
            else:
                print("tied pin without a wire:", core, pin)
    fn = path.join(E.database.get_db_root(), "LFCPNX", "tied_inputs.json")
    j = json.load(open(fn))
    for core, pins in tied.items():
        j[core] = {p: pins[p] for p in sorted(pins)}
    j["_evidence_PCIELL_CORE / PCS_CORE / PCSREFMUX8_CORE"] = ("The PCIe PHY wrapper Radiant's IP generator produces ties these pins to constant 0 in "
        "PIPE mode (one constant LUT output in its backannotated netlist); timing/fuzzers/LFCPNX/26-pcie-pins found each pin's wire by "
        "driving it from its own register. PCS pins are for PCIe (PIPE) use. PCSREFMUX8_CORE: which of Q0CLKSEL0 / Q0CLKSEL1 / Q0DIFFIOCLKSEL is on "
        "which of the three wires cannot be told apart (one net).")
    json.dump(j, open(fn, "w"), indent=1)
    open(fn, "a").write("\n")
    print("tied inputs:", {c: len(p) for c, p in tied.items()})


def main():
    out_json, work = sys.argv[1], sys.argv[2]
    write, vote = "--write" in sys.argv, "--vote" in sys.argv
    dev = E.Device(E.FAMILY, E.DEVICE)
    cands, counts = {}, defaultdict(int)
    votes = defaultdict(lambda: defaultdict(int))
    fixed, noarc = set(), defaultdict(int)
    unplaced = defaultdict(set)
    for fasm in sorted(glob.glob(path.join(work, "design_*.fasm"))):
        i = re.search(r'design_(\w+)\.fasm', fasm).group(1)
        vo = path.join(work, "design_{}_9.vo".format(i))
        if not path.exists(vo):
            continue
        routing = E.Routing(dev, fasm)
        member2cell, cell2ports = E.parse_vo(vo)
        site = E.parse_twr([path.join(work, "design_{}.twr".format(i))], member2cell)
        port2site, pin2site = E.parse_pad(path.join(work, "design_{}.pad".format(i)))
        for cell, ports in cell2ports.items():
            for p in ports:
                if port2site.lookup(p):
                    site[cell] = port2site.lookup(p)
        sdf = parse_sdf_file(vo[:-3] + ".sdf").cells["top"]
        arcs = [(tuple(E.unescape(x) for x in f.rsplit("/", 1)), tuple(E.unescape(x) for x in t.rsplit("/", 1)))
                for f, t in sorted(sdf.interconnect.keys())]
        E.place_from_routing(dev, routing, arcs, site)
        blk = {c: m.group(1) or m.group(2) for c, s in site.items() for m in [SITE_RE.match(s)] if m}
        print("design", i, "arcs", len(arcs), "block cells", blk, flush=True)
        fw = B.Forward(dev, routing)
        cache = {}
        for src, dst in arcs:
            if src[0] in blk and dst[0] in blk:
                fixed.add((blk[src[0]], src[1], blk[dst[0]], dst[1]))
                continue
            for (cell, pin), other, is_input in ((dst, src, True), (src, dst, False)):
                if cell not in blk:
                    continue
                if other[0] not in site:
                    unplaced[blk[cell], pin].add(other[0] + "/" + other[1])
                    continue
                tt, wname = pin_wire(blk[cell], pin)
                tr, tc = dev.tiles_of[tt][0]
                pin_w = ("W", tr, tc, wname)
                if is_input:
                    sk = frozenset(E.pin_keys(dev, site[other[0]], other[1], routing, {}))
                    if not sk:
                        continue
                    if sk not in cache:
                        cache[sk] = fw.reach(sk)
                    cs = {(B.rel(pin_w, tr, tc), B.rel(k, tr, tc)) for k in cache[sk]
                          if k[0] == "W" and k[1] <= 2 and B.INPUT_WIRE_RE.match(k[3])}
                else:
                    cs = set()
                    for dk in E.pin_keys(dev, site[other[0]], other[1], routing, {}):
                        seen, fr = {dk}, [dk]
                        while fr and len(seen) < 20000:
                            nx = []
                            for k in fr:
                                for s_ in drv(routing, k):
                                    if s_ not in seen:
                                        seen.add(s_)
                                        nx.append(s_)
                            fr = nx
                        cs |= {(B.rel(k, tr, tc), B.rel(pin_w, tr, tc)) for k in seen
                               if k[0] == "W" and k[1] <= 2 and not drv(routing, k)}
                key = (tt, pin, "in" if is_input else "out")
                if not cs:
                    noarc[key] += 1
                    continue
                cands[key] = cs if key not in cands else cands[key] & cs
                counts[key] += 1
                for c_ in cs:
                    votes[key][c_] += 1
    result, report = defaultdict(list), {}
    stat = defaultdict(int)
    for (tt, pin, dr), cs in sorted(cands.items()):
        n = counts[tt, pin, dr]
        ranked = sorted(votes[tt, pin, dr].items(), key=lambda kv: -kv[1])
        unan = len(cs) == 1 and ranked[0][1] == n
        how = "unanimous" if unan and n >= FEW_ARCS.get(pin, MIN_ARCS) else None
        if not how and vote and ranked[0][1] >= VOTE_SHARE * n and n >= MIN_ARCS and (len(ranked) < 2 or ranked[1][1] <= 0.5 * n):
            how = "voted"
        report["{} {} {}".format(tt, pin, dr)] = dict(arcs=n, how=how, votes=[[list(c_), v] for c_, v in ranked[:3]])
        stat[how or "unresolved"] += 1
        if how:
            result[tt].append((ranked[0][0][0], ranked[0][0][1], pin, dr))
    for tt, pin, dr in noarc:
        if (tt, pin, dr) not in counts:
            report["{} {} {}".format(tt, pin, dr)] = dict(arcs=0, how=None, votes=[])
            stat["no candidates"] += 1
    json.dump(dict(conns={k: sorted(v) for k, v in result.items()}, report=report, fixed=sorted(fixed), unplaced={"/".join(k): sorted(v) for k, v in sorted(unplaced.items()) if (pin_wire(*k)[0], k[1]) not in {c[:2] for c in cands} and k not in {p for f_ in fixed for p in (f_[:2], f_[2:])}}),
              open(out_json, "w"), indent=1)
    print(dict(stat), "| fixed pairs", len(fixed))
    offs = {}
    for a in sys.argv:
        if a.startswith("--clkoff="):
            pat = json.load(open(a.split("=")[1]))
            for i in range(1, 14):                 # the first family ties the PCS clocks low
                offs[str(i)] = {"PMACLKIN", "RXCLK", "TXCLK", "CCCLK"}
            for i in range(12):
                offs[str(14 + i)] = {c for c in pat if i in pat[c]}
    clocks = []                                    # (tile type, to, from)
    if offs:
        found, n = clock_conns(dev, work, offs)
        for pin, wires in sorted(found.items()):
            if pin.startswith(("LINK", "LMMICLK")):
                assert len(wires) == 1, (pin, wires)
                tiles = [("PCIE_LL", "J{}_PCIELL_CORE_PCIELL0".format(pin), wires[0])]
            else:
                assert len(wires) == 4, (pin, wires)
                tiles = [("PCS_%d" % k, "J{}_PCS_CORE_PCS{}".format(pin, k), w) for k, w in enumerate(wires)]
            for tt, to, (c, w) in tiles:
                tr, tc = dev.tiles_of[tt][0]
                clocks.append((tt, to, B.rel(("W", 1, c, w), tr, tc)))
        for k in range(4):                         # the lanes' LMMICLK: JCLK1 of the CIB below the PCS tile
            clocks.append(("PCS_%d" % k, "JLMMICLK_PCS_CORE_PCS%d" % k, "S1:JCLK1"))
        for k in range(2):                         # clock outputs, into the top mid mux
            clocks.append(("PCIE_LL", "G:JPCIEUSRCLK%d_TMID_CORE_TMIDMUX" % k, "JLINK%d_CKUSRO_PCIELL_CORE_PCIELL0" % k))
        # traced to its register in designs 26-28 (SCAN_PINS=1)
        clocks.append(("PCIE_LL", "JSCAN_CLK_PCIELL_CORE_PCIELL0", "S1E19:JCLK0"))
        clocks += [("PCS_0", to, frm) for pin, to, frm in REFMUX]
        print("clock connections:", len(clocks), "from", n, "designs")
    if write:
        for tt in sorted(set(result) | {c[0] for c in clocks}):
            B.write_conns(tt, [(to, frm) for to, frm, pin, dr in result.get(tt, ())] + [(to, frm) for t, to, frm in clocks if t == tt])
        write_tied(work, result, clocks, dev)


if __name__ == "__main__":
    main()
