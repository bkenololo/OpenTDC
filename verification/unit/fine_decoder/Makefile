SIM ?= icarus
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(CURDIR)/../../../rtl/core/fine_decoder.sv
COCOTB_TOPLEVEL = fine_decoder
COCOTB_TEST_MODULES = test_fine_decoder
COMPILE_ARGS += -g2012
include $(shell cocotb-config --makefiles)/Makefile.sim
