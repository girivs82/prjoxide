# LFCPNX: the hard PCIe link layer (PCIELL, 4CH) wired to the PCIe x4 PHY (PCSX4 in PIPE mode, from the MPCS
# module Radiant's IP generator produces), with every fabric input driven by its own register and every fabric
# output captured by its own, so each pin's SDF arc starts or ends at a register whose route is traceable. For
# inferring the pin connections (tools/radiant-fuzz/infer_pcie_conns.py).
#
# The IP source and PCIELL.v are not in the repo. PCIE_IP_DIR must hold
#   m_pcie/rtl/m_pcie.v   the generated MPCS module, PCIe x4, with the ports that only connect to the PCIELL
#                         brought out (see fuzzers/LFCPNX/180-pcie-ll/README.md)
#   PCIELL.v, PCSX4.v     the primitives' port lists (Radiant cae_library/simulation/verilog/lfcpnx)
# The IP ties the PCS's other PIPE / reset / clock inputs to constant 0 through one shared LUT, which hides which
# wire is which. PCS_TIES=1 drives each of them from its own register instead.
#
# Usage: gen_pcie_pins.py <basename> [PCIELL_PARAM=VALUE ...]   (writes <basename>.v and <basename>.pdc)
import os
import random
import re
import sys

IP = os.environ["PCIE_IP_DIR"]
# test pins, tied low unless SCAN_PINS=1 (then driven from registers, as are the quad-level PCS ones)
SCAN_PINS = bool(os.environ.get("SCAN_PINS"))
PIPE_TIE = set() if SCAN_PINS else {"SCAN_CLK", "SCAN_RST"}


def ports_of(text, modname):
    m0 = re.search(r'module\s+%s\s*[#(]' % modname, text)
    body = text[m0.start():text.index('endmodule', m0.start())]
    out = []
    for m in re.finditer(r'^\s*(input|output)\s+(?:wire\s+|reg\s+)?(\[[^\]]+\])?\s*([A-Za-z_]\w*(?:\s*,\s*\w+)*)\s*;',
                         body, re.M):
        for n in m.group(3).split(','):
            out.append((m.group(1), m.group(2) or '', n.strip()))
    return out


def width(w):
    if not w:
        return 1
    a, b = [int(x) for x in re.findall(r'\d+', w)][:2]
    return abs(a - b) + 1


msrc = open(os.path.join(IP, "m_pcie/rtl/m_pcie.v")).read()
mp = ports_of(msrc, "m_pcie")
for m in re.finditer(r'(input|output) \[(\d+):0\] (\w+_LL_[io]) ;', msrc):
    if m.group(3) not in [n for _, _, n in mp]:
        mp.append((m.group(1), '[%s:0]' % m.group(2), m.group(3)))
lp = ports_of(open(os.path.join(IP, "PCIELL.v")).read(), "PCIELL")
mnames = {n: (d, w) for d, w, n in mp}

# PIPE pins wired between the PCIELL and the PCS (fixed wiring inside the device, no fabric routing)
O2I = dict(BLOCK_ALIGN_CONTROL='block_align_control', LOCAL_GET_PRESET_COEF='local_get_preset_coef',
           LOCAL_GET_PRESET_INDEX='local_get_preset_index', POWER_DOWN='power_down', RATE='rate',
           REMOTE_EQ_RX_DEEMPH='remote_eq_rx_deemph', REMOTE_EQ_RX_PRESET='remote_eq_rx_preset', REMOTE_FS='remote_fs',
           REMOTE_LF='remote_lf', RX_EI_DISABLE='rx_ei_disable', RX_EQ_EVAL='rx_eq_eval', INVALID_REQUEST='invalid_request',
           RX_POLARITY='rx_polarity', RX_PRESET_HINT='rx_preset_hint', RX_PRESET_HINT_ENABLE='rx_preset_hint_en',
           TX_CLKREQ_N='tx_clkreq_n', TX_CM_DISABLE='tx_cm_disable', TX_COMPLIANCE='tx_compliance', TX_DATA='tx_data',
           TX_DATA_VALID='tx_data_valid', TX_DATAK='tx_datak', TX_DEEMPH='tx_deemph', TX_DEEMPH_WINDOW='tx_deemph_window',
           TX_DETECT_RX_LOOPBACK='tx_detect_rx_loopback', TX_ELEC_IDLE='tx_elec_idle', TX_MARGIN='tx_margin',
           TX_START_BLOCK='tx_start_block', TX_SWING='tx_swing', TX_SYNC_HEADER='tx_sync_header')
I2O = dict(LOCAL_FS='local_fs', LOCAL_GET_TX_COEF_VALID='local_get_tx_coef_valid',
           LOCAL_GET_TX_PRESET_COEF='local_get_tx_preset_coef', LOCAL_IF='local_lf', PHY_STATUS='phy_status',
           RX_CLKREQ_N='rx_clkreq_n', RX_DATA='rx_data', RX_DATA_EN='rx_data_enable', RX_DATA_VALID='rx_data_valid',
           RX_DATAK='rx_datak', RX_ELEC_IDLE='rx_elec_idle', RX_EQ_EVAL_FEEDBACK_DIR='rx_eq_eval_feedback_dir',
           RX_EQ_EVAL_FEEDBACK_FROM='rx_eq_eval_feedback_fom', RX_START_BLOCK='rx_start_block', RX_STATUS='rx_status',
           RX_SYNC_HEADER='rx_sync_header', RX_VALID='rx_valid', TX_DATA_EN='tx_data_enable', WIDTH_2G5='width_2g5',
           WIDTH_5G0='width_5g0', WIDTH_8G0='width_8g0')
# PCIELL pins with a dedicated counterpart in the PCS wrapper but not in the two tables above
LL_FIXED = {'LINK0_CK250I': 'mo_pipe_usr_clk_LL_o[0]', 'LINK1_CK250I': 'mo_pipe_usr_clk_LL_o[3]',
            'PIPE_TX_CLKACK_N_X4': 'mo_clkreq_oe', 'PIPE_TX_CLKACK_N_X1': 'mo_clkreq_oe[3]',
            'LINK0_SEL_PCLK1_AUX0': 'mo_aux[0]', 'LINK1_SEL_PCLK1_AUX0': 'mo_aux[1]', 'BIFUR_SEL': 'll_BIFUR_SEL',
            'LINK0_CSR_PIPE_RESET': 'll_csr0', 'LINK1_CSR_PIPE_RESET': 'll_csr1'}
MP_FIXED = {'pipe_usr_clk_LL_o': 'mo_pipe_usr_clk_LL_o', 'pipe_clkreq_oe_LL_o': 'mo_clkreq_oe',
            'sel_pclk1_aux0_LL_o': 'mo_aux', 'bifur_sel_LL_i': 'll_BIFUR_SEL', 'link0_csr_pipe_reset_i': 'll_csr0',
            'link1_csr_pipe_reset_i': 'll_csr1'}
L = ["  wire [3:0] mo_pipe_usr_clk_LL_o, mo_clkreq_oe; wire [1:0] mo_aux; wire [2:0] ll_BIFUR_SEL;",
     "  wire [3:0] ll_csr0; wire ll_csr1;"]
lconn, mconn = dict(LL_FIXED), dict(MP_FIXED)
for d, w, n in lp:
    k = n[5:] if n.startswith('PIPE_') else None
    if n in lconn:
        continue
    if d == 'output' and k in O2I:
        mn = 'pipe_%s_LL_i' % O2I[k]
    elif d == 'input' and k in I2O:
        mn = 'pipe_%s_LL_o' % I2O[k]
    else:
        continue
    assert mn in mnames and width(w) == width(mnames[mn][1]), (n, mn)
    wn = 'p_' + n
    L.append("  wire %s %s;" % (w, wn))
    lconn[n] = mconn[mn] = wn

# PCS fabric pins (per lane) a PCIe design uses; pins of the other PCS modes stay out
PCS_PINS = re.compile(r'^(lmmi_(?!clk)|mpcs_(tx|rx)_pcs_rstn_i|mpcs_perstn_i|mpcs_(phyrdy|ready|pwrst|speed|rxidle|rxval|ebuf_\w+|'
                      r'fomack|fomrslt|get_lsync|rx_get_lalign|rx_fifo_st|tx_fifo_st)_o)')
PCS_CLKS_IN = re.compile(r'^lmmi_clk_i_')
PCS_CLKS_OUT = re.compile(r'^mpcs_(tx|rx)_out_clk_o_')
REFCLK = re.compile(r'refclk|diffioclk|clksel|refmux|rext|refret|rxp_i|rxn_i|txp_o|txn_o', re.I)
ins, outs, clkout = [], [], []


def use_in(w, name):
    wn = 'i_' + name
    ins.append((wn, width(w)))
    return wn


def use_out(w, name):
    wn = 'o_' + name
    outs.append((wn, width(w)))
    return wn


for d, w, n in lp:
    if n in lconn:
        continue
    if n in PIPE_TIE:
        lconn[n] = "1'b0"
    elif d == 'input':
        if re.search(r'CKUSRI$|^LMMICLK$', n):
            # CLK_OFF=<pin,pin>: leave those clock inputs at 0, to tell the clock wires apart
            lconn[n] = "1'b0" if n in os.environ.get("CLK_OFF", "").split(",") else 'clk'
        else:
            lconn[n] = use_in(w, n)
    elif re.search(r'CKUSRO$', n):
        lconn[n] = 'oc_' + n
        clkout.append(lconn[n])
    else:
        lconn[n] = use_out(w, n)
for d, w, n in mp:
    if n in mconn:
        continue
    if PCS_CLKS_IN.search(n):
        mconn[n] = 'clk'
    elif PCS_CLKS_OUT.search(n):
        mconn[n] = 'oc_' + n
        clkout.append(mconn[n])
    elif PCS_PINS.search(n):
        mconn[n] = use_in(w, n) if d == 'input' else use_out(w, n)
    elif d == 'input':
        mconn[n] = '' if REFCLK.search(n) else "{%d{1'b0}}" % width(w)
    else:
        mconn[n] = ''

# PCS inputs the IP ties to 0 in PCIe mode (per lane and per quad)
TIED = """PIPE_TX_DATA_PCS_TX_DATA PIPE_RX_DEEMPH_PCS_TX_DATA PIPE_TX_DEEMPH PIPE_REMOTE_FS_PCS_TX_DATA
PIPE_REMOTE_LF_PCS_TX_DATA PIPE_PRESET_INDX_PCS_TX_DATA PIPE_RX_PRESET_PCS_TX_DATA PIPE_TX_DATAK_PCS_TX_DATA
PIPE_RX_PRESET_HINT PIPE_TX_MARGIN PIPE_POWER_DOWN PIPE_RATE PIPE_TX_DEEMPH_PCS_TX_DATA PIPE_TX_SYNC_HDR_PCS_TX_DATA
ACTACMD ACTDR11 ACTEN ACTHIGHZ CLKREQI MPCS_RX_URSTN MPCS_TX_URSTN PERSTN PIPE_BLKALGNCTRL
PIPE_INVALID_REQUEST PIPE_L1PMSSEN PIPE_L1X_ENTRY_REQ PIPE_LOCAL_GET_PRESET_COEF PIPE_RXEI_DIS PIPE_RX_EQEVAL PIPE_RX_POL
PIPE_RX_PRESET_HINTEN PIPE_TXCOMM_DIS PIPE_TXDETECTRX PIPE_TX_CLKREQ PIPE_TX_COMP_PCS_TX_DATA PIPE_TX_DATA_VLD PIPE_TX_EI
PIPE_TX_START_BLK_PCS_TX_DATA PIPE_TX_SWING""".split()
TIED_CLK = "PMACLKIN RXCLK TXCLK CCCLK".split()     # clock inputs: from the design's clock, or 0 if in CLK_OFF


def drive_ties(src):
    """Give every tied PCSX4 input (lanes 0-3) its own register, clocked by the lane's LMMI clock."""
    px = open(os.path.join(IP, "PCSX4.v")).read()
    i = src.index("u_PCSX4_PIPE (")
    j = re.compile(r'\)\s*\)\s*;').search(src, i).end()
    inst, pos = src[i:j], 0
    for k in range(4):
        for p in TIED:
            m = re.search(r'input\s*(\[[^\]]*\])?\s*CH%d_%s\b' % (k, p), px)
            w = width(m.group(1) or '')
            inst, n = re.subn(r'\.CH%d_%s\s*\((?:[^()]|\([^()]*\))*\)' % (k, p),
                              lambda _: '.CH%d_%s(tie_q[%d:%d])' % (k, p, pos + w - 1, pos), inst)
            assert n == 1, (k, p, n)
            pos += w
    for p in ("ALTCLK_SEL", "ACTMD", "SCAN_CLK", "SCAN_RST") if SCAN_PINS else ():
        inst, n = re.subn(r'\.%s\s*\((?:[^()]|\([^()]*\))*\)' % p, lambda _: '.%s(tie_q[%d])' % (p, pos), inst)
        assert n == 1, (p, n)
        pos += 1
    off = os.environ.get("CLK_OFF", "").split(",")
    lclk = re.search(r'\.CH0_LMMICLK\s*\(([^()]*)\)', inst).group(1)
    for k in range(4):
        for p in TIED_CLK:
            inst, n = re.subn(r'\.CH%d_%s\s*\([^()]*\)' % (k, p), lambda _: ".CH%d_%s(%s)" % (k, p, "1'b0" if p in off else lclk), inst)
            assert n == 1, (k, p, n)
    clk = re.search(r'\.CH0_LMMICLK\s*\(([^()]*)\)', inst).group(1)
    seed = re.search(r'\.CH0_LMMIWR_RDN\s*\(([^()]*)\)', inst).group(1)
    a = src.rindex("PCSX4 #(", 0, i)
    order = list(range(pos))
    random.shuffle(order)
    regs = ["reg [%d:0] tie_q;" % (pos - 1), "always @(posedge %s) begin" % clk]
    prev = None
    for x in order:
        regs.append("  tie_q[%d] <= %s;" % (x, "%s ^ tie_q[%d]" % (seed, order[-1]) if prev is None else "tie_q[%d] ^ %s" % (prev, seed)))
        prev = x
    regs.append("end")
    return src[:a] + "\n".join(regs) + "\n" + src[a:i] + inst + src[j:], pos


NT = 0
if os.environ.get("PCS_TIES"):
    msrc, NT = drive_ties(msrc)
base = sys.argv[1]
params = [a.split('=', 1) for a in sys.argv[2:]]
if not any(k == 'MODESEL' for k, v in params):
    params.insert(0, ['MODESEL', '4CH'])
NI, NO = sum(w for _, w in ins), sum(w for _, w in outs)
v = ["module top(input clk, input d, output q);", "  reg [%d:0] s; reg [%d:0] c;" % (NI - 1, NO - 1)]
bit = 0
for n, w in ins:
    v.append("  wire [%d:0] %s = s[%d:%d];" % (w - 1, n, bit + w - 1, bit))
    bit += w
v += ["  wire [%d:0] %s;" % (w - 1, n) for n, w in outs]
v += ["  wire %s;" % n for n in clkout]
v += L
# a register chain in random order: every pin's register is different and cannot be merged or removed
order = list(range(1, NI))
random.shuffle(order)
v += ["  always @(posedge clk) begin", "    s[0] <= d ^ s[%d];" % order[-1]]
prev = 0
for k in order:
    v.append("    s[%d] <= s[%d] ^ d;" % (k, prev))
    prev = k
v.append("  end")
v.append("  always @(posedge clk) c <= {%s};" % ", ".join(n for n, w in reversed(outs)))
# the block's clock outputs: 2 registers each, so the clock net is really routed
for i, n in enumerate(clkout):
    v.append("  reg [1:0] k%d; always @(posedge %s) k%d <= {k%d[0], d};" % (i, n, i, i))
# observe the capture registers through a registered XOR chain in groups (XOR of registers only)
v.append("  reg [%d:0] x;" % ((NO - 1) // 16))
v.append("  always @(posedge clk) begin")
for g in range((NO - 1) // 16 + 1):
    v.append("    x[%d] <= ^c[%d:%d];" % (g, min(NO - 1, g * 16 + 15), min(NO - 1, g * 16)))
v.append("  end")
v.append("  assign q = ^x ^ ^{%s};" % ", ".join("k%d[1]" % i for i in range(len(clkout))))
v.append("  m_pcie u_mpcs (%s);" % ",\n    ".join(".%s(%s)" % (n, mconn[n]) for _, _, n in mp))
v.append("  PCIELL #(%s) u_pcie (%s);" % (", ".join('.%s("%s")' % tuple(p) for p in params),
                                          ",\n    ".join(".%s(%s)" % (n, lconn[n]) for _, _, n in lp)))
v.append("endmodule")
open(base + ".v", "w").write("\n".join(v) + "\n" + msrc)
open(base + ".pdc", "w").write("".join(
    "ldc_set_location -site {%s} [get_ports %s]\nldc_set_port -iobuf {IO_TYPE=LVCMOS33} [get_ports %s]\n" % (s, p, p)
    for p, s in (("clk", "R4"), ("d", "R5"), ("q", "M9"))))
print("inputs %d outputs %d clocks out %d pcs ties %d" % (NI, NO, len(clkout), NT))
