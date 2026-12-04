import os,random,subprocess,json
random.seed(7); C="LMMICLK LINK0_CKUSRI LINK1_CKUSRI PMACLKIN RXCLK TXCLK CCCLK".split(); pat={}; used=set()
for c in C:
    while True:
        m=random.sample(range(12),6); k=frozenset(m)
        if k not in used: used.add(k); pat[c]=sorted(m); break
json.dump(pat,open("clkoff.json","w"))
G=os.path.join(os.path.dirname(os.path.abspath(__file__)), "gen_pcie_pins.py")
for i in range(12):
    e=dict(os.environ,PCS_TIES="1",PCIE_IP_DIR="../ip",CLK_OFF=",".join(c for c in C if i in pat[c]))
    print(14+i,e["CLK_OFF"],subprocess.run(["python3",G,"w/design_%d"%(14+i)],env=e,capture_output=True,text=True).stdout.strip())
