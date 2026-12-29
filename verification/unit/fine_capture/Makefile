SIM ?= icarus
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(CURDIR)/../../../rtl/core/fine_capture.sv
COCOTB_TOPLEVEL = fine_capture
COCOTB_TEST_MODULES = test_fine_capture
COMPILE_ARGS += -g2012
include $(shell cocotb-config --makefiles)/Makefile.sim
