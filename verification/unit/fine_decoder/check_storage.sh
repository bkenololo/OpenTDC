#!/bin/sh
yosys -q -p 'read_verilog -sv ../../../rtl/core/fine_decoder.sv; hierarchy -top fine_decoder; proc; opt; select -assert-none t:*latch* t:*dff* t:$sr' && echo "PASS: tidak ada latch/flip-flop"
