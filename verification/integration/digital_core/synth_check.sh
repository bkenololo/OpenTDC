#!/bin/sh
yosys -q -p 'read_verilog -sv ../../../rtl/core/*.sv ../../../rtl/top/opentdc_core.sv; synth -flatten -top opentdc_core; check -assert; select -assert-none t:$_*LATCH*; select -assert-count 102 t:$_*DFF*' && echo "PASS: sintesis, check, tanpa latch, 102 flip-flop"
