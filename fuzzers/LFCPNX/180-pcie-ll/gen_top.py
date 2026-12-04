#!/usr/bin/env python3
"""top: generated MPCS (m_pcie, PCIe x4, PIPE ports exposed) + hard PCIELL wired to it by name.
Other inputs from one register, refclks open, unconnected outputs XOR-reduced.
argv: outname [PCIELL_PARAM=VALUE ...]"""
import re, sys, os
here = os.path.dirname(os.path.abspath(__file__))
def ports_of(text, modname):
    m0 = re.search(r'module\s+%s\s*[#(]' % modname, text)
    body = text[m0.start():text.index('endmodule', m0.start())]
    out = []
    for m in re.finditer(r'^\s*(input|output|inout)\s+(?:wire\s+|reg\s+)?(\[[^\]]+\])?\s*([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*;', body, re.M):
        for n in m.group(3).split(','): out.append((m.group(1), m.group(2) or '', n.strip()))
    return out
def width(w):
    if not w: return 1
    a, b = [int(x) for x in re.findall(r'\d+', w)][:2]
    return abs(a - b) + 1
msrc = open(os.path.join(here, "m_pcie/rtl/m_pcie.v")).read()
mp = ports_of(msrc, "m_pcie")
# m_pcie.v declares the six added ports on one line; pick them up too
for m in re.finditer(r'(input|output) \[(\d+):0\] (\w+_LL_[io]) ;', msrc):
    if m.group(3) not in [n for _, _, n in mp]: mp.append((m.group(1), '[%s:0]' % m.group(2), m.group(3)))
lp = ports_of(open(os.path.join(here, "../PCIELL.v")).read(), "PCIELL")
# PCIELL output -> m_pcie input
o2i = {'BLOCK_ALIGN_CONTROL':'block_align_control','LOCAL_GET_PRESET_COEF':'local_get_preset_coef','LOCAL_GET_PRESET_INDEX':'local_get_preset_index',
 'POWER_DOWN':'power_down','RATE':'rate','REMOTE_EQ_RX_DEEMPH':'remote_eq_rx_deemph','REMOTE_EQ_RX_PRESET':'remote_eq_rx_preset',
 'REMOTE_FS':'remote_fs','REMOTE_LF':'remote_lf','RX_EI_DISABLE':'rx_ei_disable','RX_EQ_EVAL':'rx_eq_eval','INVALID_REQUEST':'invalid_request',
 'RX_POLARITY':'rx_polarity','RX_PRESET_HINT':'rx_preset_hint','RX_PRESET_HINT_ENABLE':'rx_preset_hint_en','TX_CLKREQ_N':'tx_clkreq_n',
 'TX_CM_DISABLE':'tx_cm_disable','TX_COMPLIANCE':'tx_compliance','TX_DATA':'tx_data','TX_DATA_VALID':'tx_data_valid','TX_DATAK':'tx_datak',
 'TX_DEEMPH':'tx_deemph','TX_DEEMPH_WINDOW':'tx_deemph_window','TX_DETECT_RX_LOOPBACK':'tx_detect_rx_loopback','TX_ELEC_IDLE':'tx_elec_idle',
 'TX_MARGIN':'tx_margin','TX_START_BLOCK':'tx_start_block','TX_SWING':'tx_swing','TX_SYNC_HEADER':'tx_sync_header'}
i2o = {'LOCAL_FS':'local_fs','LOCAL_GET_TX_COEF_VALID':'local_get_tx_coef_valid','LOCAL_GET_TX_PRESET_COEF':'local_get_tx_preset_coef',
 'LOCAL_IF':'local_lf','PHY_STATUS':'phy_status','RX_CLKREQ_N':'rx_clkreq_n','RX_DATA':'rx_data','RX_DATA_EN':'rx_data_enable',
 'RX_DATA_VALID':'rx_data_valid','RX_DATAK':'rx_datak','RX_ELEC_IDLE':'rx_elec_idle','RX_EQ_EVAL_FEEDBACK_DIR':'rx_eq_eval_feedback_dir',
 'RX_EQ_EVAL_FEEDBACK_FROM':'rx_eq_eval_feedback_fom','RX_START_BLOCK':'rx_start_block','RX_STATUS':'rx_status','RX_SYNC_HEADER':'rx_sync_header',
 'RX_VALID':'rx_valid','TX_DATA_EN':'tx_data_enable','WIDTH_2G5':'width_2g5','WIDTH_5G0':'width_5g0','WIDTH_8G0':'width_8g0'}
mnames = {n: (d, w) for d, w, n in mp}
lconn, mconn, used_m = {}, {}, set()
extra = {'LINK0_CSR_PIPE_RESET':'link0_csr_pipe_reset_i','LINK1_CSR_PIPE_RESET':'link1_csr_pipe_reset_i'}
L = ["module %s(input clk, input d, output reg q);" % sys.argv[1], "  reg dr; always @(posedge clk) dr <= d;"]
for d, w, n in lp:
    k = n[5:] if n.startswith('PIPE_') else None
    if d == 'output' and (k in o2i or n in extra):
        mn = extra.get(n) or 'pipe_%s_LL_i' % o2i[k]
        assert mn in mnames and mnames[mn][0] == 'input', mn
        assert width(w) == width(mnames[mn][1]), (n, mn)
        L.append("  wire %s ll_%s;" % (w, n)); lconn[n] = 'll_' + n; mconn[mn] = 'll_' + n; used_m.add(mn)
    elif d == 'input' and k in i2o:
        mn = 'pipe_%s_LL_o' % i2o[k]
        assert mn in mnames and mnames[mn][0] == 'output', mn
        assert width(w) == width(mnames[mn][1]), (n, mn)
        L.append("  wire %s mo_%s;" % (w, mn)); lconn[n] = 'mo_' + mn; mconn[mn] = 'mo_' + mn; used_m.add(mn)
L.append("  wire [3:0] mo_pipe_usr_clk_LL_o;"); mconn['pipe_usr_clk_LL_o'] = 'mo_pipe_usr_clk_LL_o'; used_m.add('pipe_usr_clk_LL_o')
lconn['LINK0_CK250I'] = 'mo_pipe_usr_clk_LL_o[0]'
L.append("  wire [3:0] mo_clkreq_oe; wire [1:0] mo_aux; wire [2:0] ll_BIFUR_SEL;")
mconn['pipe_clkreq_oe_LL_o'] = 'mo_clkreq_oe'; mconn['sel_pclk1_aux0_LL_o'] = 'mo_aux'; mconn['bifur_sel_LL_i'] = 'll_BIFUR_SEL'
lconn['PIPE_TX_CLKACK_N_X4'] = 'mo_clkreq_oe'; lconn['PIPE_TX_CLKACK_N_X1'] = 'mo_clkreq_oe[3]'
lconn['LINK0_SEL_PCLK1_AUX0'] = 'mo_aux[0]'; lconn['LINK1_SEL_PCLK1_AUX0'] = 'mo_aux[1]'; lconn['BIFUR_SEL'] = 'll_BIFUR_SEL'
lconn['LINK1_CK250I'] = 'mo_pipe_usr_clk_LL_o[3]'
xo = []; xm = []
for d, w, n in lp:
    if n in lconn: continue
    if d == 'input': lconn[n] = "{%d{1'b0}}" % width(w)
    else: L.append("  wire %s lo_%s;" % (w, n)); lconn[n] = 'lo_' + n; xo.append('lo_' + n)
for d, w, n in mp:
    if n in mconn: continue
    if d == 'input': mconn[n] = '' if re.search(r'refclk|diffioclk', n, re.I) else "{%d{1'b0}}" % width(w)
    else: L.append("  wire %s mx_%s;" % (w, n)); mconn[n] = 'mx_' + n; xm.append('mx_' + n)
# PIPE outputs consumed by PCIELL also feed the XOR? no: keep them single-load
params = [a.split('=', 1) for a in sys.argv[2:]]
if not any(k == 'MODESEL' for k, v in params): params.insert(0, ['MODESEL', '4CH'])
ps = ", ".join('.%s("%s")' % (k, v) for k, v in params)
L.append("  m_pcie u_mpcs (%s);" % ",\n    ".join(".%s(%s)" % (n, mconn[n]) for _, _, n in mp))
L.append("  PCIELL #(%s) u_pcie (%s);" % (ps, ",\n    ".join(".%s(%s)" % (n, lconn[n]) for _, _, n in lp)))
K = int(os.environ.get('NXOR', '2'))
W = {('lo_' + n): width(w) for d, w, n in lp}; W.update({('mx_' + n): width(w) for d, w, n in mp})
nck = lambda l: [x for x in l if not re.search(r'CK|clk', x)]
pick = sorted(nck(xo), key=lambda x: W[x])[:K] + sorted(nck(xm), key=lambda x: W[x])[:K]
L.append('  always @(posedge clk) q <= ^{dr, %s};' % ', '.join(pick))
L.append("endmodule")
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
open("%s/%s.v" % (out, out), "w").write("\n".join(L) + "\n" + msrc)
print("pciell ports", len(lp), "mpcs ports", len(mp), "wired", len(used_m), "xor", len(xo))
