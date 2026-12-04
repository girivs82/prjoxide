import json,re
from collections import Counter
L={}
for l in open("leg/b/leg.v".replace("leg.v","build.log"),errors="replace"):
    m=re.search(r"Cannot set (\w+) = ZZQ_INVALID.*valid ones are \{(.*?)\}",l)
    if m: L[m.group(1)]=[x.strip() for x in m.group(2).split(",")]
base={m.group(1):m.group(2) for m in re.finditer(r'defparam u_pcie\.([A-Z0-9_]+) = "((?!0b)[^"]*)";',open("base_netlist.v").read())}
json.dump(L,open("enum_legal.json","w"),indent=0)
print(len(L),"legal sets;",len(base),"string attrs; missing:",[a for a in base if a not in L][:10])
print("baseline not legal:",[(a,base[a],L[a][:4]) for a in L if a in base and base[a] not in L[a]][:10])
print("value counts:",sorted(Counter(len(v) for v in L.values()).items()))
tot=sum(len(v)-1 for v in L.values() if len(v)>2); print("extra values in multi-valued attrs:",tot)
