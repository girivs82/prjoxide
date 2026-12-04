#!/bin/bash
# in the guest: build w/design_N (argument N): routed design, readback bitstream, grade-9 SDF, timing report.
# A licence problem creates STOP, and no further build starts.
P=/home/radiant/work/pcie-probe/pins; n=$1; [ -e $P/STOP ] && { echo "$n SKIPPED (STOP)"; exit 0; }
cd $P/w || exit 1; ulimit -c 0
export BITSTREAM_CACHE=/bin/true FORCE_REBUILD=1 RBK_MODE=1 RADIANTDIR=${RADIANTDIR:-/home/radiant/lscc/radiant/2026.1}
T=design_$n.tmp; R=/work/prjoxide
bash $R/radiant.sh LFCPNX-100 design_$n > design_$n.log 2>&1
if grep -qiE 'licen[sc]e.*(error|fail|invalid|expired|not found|denied|unable|cannot|checkout)|(error|fail|unable|cannot).*licen[sc]e|FLEXnet' design_$n.log; then echo "$n LICENCE MESSAGE" | tee -a $P/STOP; fi
[ -f design_$n.bit ] || { echo "$n FAIL $(grep -m3 -E '^ERROR' design_$n.log | cut -c1-300 | tr '\n' '|')"; exit 0; }
{ bash $R/radiant_cmd.sh backanno -sp 9 -w -o $P/w/design_${n}_9.vo $P/w/$T/par.udb
  echo 'create_clock -name clk -period 1 [get_ports {clk}]' > design_$n.sdc
  bash $R/radiant_cmd.sh timing -db-file $P/w/$T/par.udb -sdc-file design_$n.sdc -sp 9 -sethld -endpoints 1000000 -v 1000000 -nperend 4 -u 1000000 -o $P/w/design_$n.twr; } > design_$n.ba.log 2>&1
cp $T/par.pad design_$n.pad; rm -rf $T
[ -f design_${n}_9.sdf ] && echo "$n OK $(date +%T)" || echo "$n NO SDF $(tail -2 design_$n.ba.log | cut -c1-200 | tr '\n' '|')"
