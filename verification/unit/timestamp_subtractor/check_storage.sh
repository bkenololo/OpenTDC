#!/bin/sh
yosys -q -p 'read_verilog -sv ../../../rtl/core/timestamp_subtractor.sv; hierarchy -top timestamp_subtractor; proc; opt; select -assert-none t:*latch* t:*dff* t:$sr' && echo "PASS: tidak ada latch/flip-flop"
