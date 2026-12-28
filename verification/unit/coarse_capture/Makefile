SIM ?= icarus
TOPLEVEL_LANG = verilog
WIDTH ?= 24
VERILOG_SOURCES = $(CURDIR)/../../../rtl/core/coarse_capture.sv
COCOTB_TOPLEVEL = coarse_capture
COCOTB_TEST_MODULES = test_coarse_capture
COMPILE_ARGS += -g2012 -Pcoarse_capture.WIDTH=$(WIDTH)
SIM_BUILD = sim_build/w$(WIDTH)
export WIDTH
include $(shell cocotb-config --makefiles)/Makefile.sim
