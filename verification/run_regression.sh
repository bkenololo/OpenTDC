#!/bin/bash
# Usage: bash run_regression.sh [suite]   e.g. unit/fine_decoder
cd "$(dirname "$0")" || exit 2
export COCOTB_RANDOM_SEED=12345 PYTHONDONTWRITEBYTECODE=1
ONLY=${1%/}
total=0; failed=0
mkdir -p logs

report() {  # $1=status $2=name $3=log
  total=$((total+1))
  if [ $1 -eq 0 ]; then echo "PASS  $2"
  else failed=$((failed+1)); echo "FAIL  $2  (see $3)"; fi
}
sim() {     # $1=suite, rest = make variables
  local s=$1; shift
  [ -n "$ONLY" ] && [ "$ONLY" != "$s" ] && return
  local log=logs/$(echo "$s $*" | tr '/ =' '___').log
  (cd $s && rm -rf sim_build results.xml && make "$@" && test -f results.xml \
    && ! grep -qE '<(failure|error)' results.xml) > $log 2>&1
  report $? "$s $*" $log
}
check() {   # $1=suite $2=script
  [ -n "$ONLY" ] && [ "$ONLY" != "$1" ] && return
  local log=logs/$(echo "$1 $2" | tr '/ ' '__').log
  (cd $1 && sh $2) > $log 2>&1
  report $? "$1 $2" $log
}

sim   unit/coarse_counter
sim   unit/fine_capture
sim   unit/coarse_capture WIDTH=12
sim   unit/coarse_capture WIDTH=24
sim   unit/fine_decoder
check unit/fine_decoder check_storage.sh
sim   unit/timestamp_subtractor
check unit/timestamp_subtractor check_storage.sh
for d in 1 7 50 123; do sim unit/ro_model DELAY=$d; done
sim   unit/coarse_reconstruction
check unit/coarse_reconstruction check_storage.sh
sim   integration/dual_counter
sim   integration/digital_core
check integration/digital_core synth_check.sh
sim   integration/python-rtl

echo "----"
echo "TOTAL=$total FAILED=$failed"
[ $total -gt 0 ] && [ $failed -eq 0 ]
