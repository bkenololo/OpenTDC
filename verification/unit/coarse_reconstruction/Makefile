SIM ?= icarus
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(CURDIR)/../../../rtl/core/coarse_reconstruction.sv
COCOTB_TOPLEVEL = coarse_reconstruction
COCOTB_TEST_MODULES = test_coarse_reconstruction
COMPILE_ARGS += -g2012
include $(shell cocotb-config --makefiles)/Makefile.sim
