SIM ?= icarus
TOPLEVEL_LANG = verilog
R = $(CURDIR)/../../..
CORE ?= $(R)/rtl/top/opentdc_core.sv
VERILOG_SOURCES = $(R)/models/rtl/ro_model.sv $(wildcard $(R)/rtl/core/*.sv) $(CORE) $(CURDIR)/tb_core.sv
COCOTB_TOPLEVEL = tb_core
COCOTB_TEST_MODULES = test_core
COMPILE_ARGS += -g2012
include $(shell cocotb-config --makefiles)/Makefile.sim
