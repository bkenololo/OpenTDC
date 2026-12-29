#!/bin/sh
yosys -q -p 'read_verilog -sv ../../../rtl/core/coarse_reconstruction.sv; hierarchy -top coarse_reconstruction; proc; opt; select -assert-none t:*latch* t:*dff* t:$sr' && echo "PASS: tidak ada latch/flip-flop"
