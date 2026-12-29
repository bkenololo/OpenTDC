SIM ?= icarus
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(CURDIR)/../../../rtl/core/timestamp_subtractor.sv
COCOTB_TOPLEVEL = timestamp_subtractor
COCOTB_TEST_MODULES = test_timestamp_subtractor
COMPILE_ARGS += -g2012
include $(shell cocotb-config --makefiles)/Makefile.sim
