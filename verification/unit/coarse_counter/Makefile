SIM ?= icarus
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(CURDIR)/../../../rtl/core/coarse_counter.sv
COCOTB_TOPLEVEL = coarse_counter
COCOTB_TEST_MODULES = test_coarse_counter
COMPILE_ARGS += -g2012
include $(shell cocotb-config --makefiles)/Makefile.sim
