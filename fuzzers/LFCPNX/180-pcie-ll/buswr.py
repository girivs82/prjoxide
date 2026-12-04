import re,os,sys
src=open(os.path.expanduser("~/src/prjoxide-pcie/libprjoxide/prjoxide/src/bitstream.rs")).read()
def op(n): return int(re.search(n+r": u8 = (0b[01_]+|0x\w+)",src).group(1).replace("_",""),0)
A,W=op("LSC_BUS_ADDRESS"),op("LSC_BUS_WRITE")
def writes(f,hi=0x3E):
    d=open(f,"rb").read(); out=[]; i=0
    while True:
        i=d.find(bytes([A,0,0,0,hi]),i)
        if i<0: return out
        a=int.from_bytes(d[i+4:i+8],"big"); j=i+8
        while d[j]==0xff: j+=1
        if d[j]!=W: i+=1; continue
        n=int.from_bytes(d[j+2:j+4],"big"); out.append((a,d[j+1],n,d[j+4:j+4+4*n],d[j+4+4*n:j+6+4*n])); i=j
if __name__=="__main__":
    for n in sys.argv[1:]:
        w=writes("%s/b/%s.bit"%(n,n)); a=[x[0] for x in w]
        key=lambda x:((x&0xFF00)>>8,x)
        print(n,len(w),"desc:",a==sorted(a,reverse=True),"key170:",a==sorted(a,key=key,reverse=True),"flags",{x[1] for x in w},"n",{x[2] for x in w})
        if n=="nl0": print([hex(x) for x in a])
