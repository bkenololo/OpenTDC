SIM ?= icarus
TOPLEVEL_LANG = verilog
R = $(CURDIR)/../../..
TB ?= $(CURDIR)/tb_timebase.sv
REC ?= $(R)/rtl/core/coarse_reconstruction.sv
VERILOG_SOURCES = $(R)/models/rtl/ro_model.sv $(R)/rtl/core/coarse_counter.sv $(R)/rtl/core/fine_decoder.sv $(REC) $(TB)
COCOTB_TOPLEVEL = tb_timebase
COCOTB_TEST_MODULES = test_timebase
COMPILE_ARGS += -g2012
include $(shell cocotb-config --makefiles)/Makefile.sim
