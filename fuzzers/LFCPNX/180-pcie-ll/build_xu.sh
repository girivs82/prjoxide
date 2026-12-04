#!/bin/bash
# in the x86-user guest: build one netlist variant fz/NAME/b/NAME.v (logs and bitstream kept, temp removed).
# A licence problem creates fz/STOP, and no further build starts.
F=/home/radiant/work/pcie-probe/fz; n=$1; [ -e $F/STOP ] && { echo "$n SKIPPED (STOP)"; exit 0; }
cd $F/$n/b || exit 1
ulimit -c 0; export BITSTREAM_CACHE=/bin/true FORCE_REBUILD=1
bash /work/prjoxide/radiant.sh LFCPNX-100 $n > build.log 2>&1
if grep -qiE 'licen[sc]e.*(error|fail|invalid|expired|not found|denied|unable|cannot|checkout)|(error|fail|unable|cannot).*licen[sc]e|FLEXnet' build.log; then echo "$n LICENCE MESSAGE" | tee -a $F/STOP; fi
if [ -f $n.bit ]; then cp $n.tmp/map.mrp . 2>/dev/null; rm -rf $n.tmp; echo "$n OK $(date +%T)"
else echo "$n FAIL $(grep -m2 -E '^ERROR' build.log | cut -c1-300 | tr '\n' '|')"; rm -f $n.tmp/*.udb; fi
