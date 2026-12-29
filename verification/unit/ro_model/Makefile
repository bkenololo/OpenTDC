SIM ?= icarus
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(CURDIR)/../../../models/rtl/ro_model.sv
COCOTB_TOPLEVEL = ro_model
COCOTB_TEST_MODULES = test_ro_model
COMPILE_ARGS += -g2012
ifneq ($(DELAY),)
COMPILE_ARGS += -Pro_model.STAGE_DELAY_PS=$(DELAY)
endif
SIM_BUILD = sim_build/d$(if $(DELAY),$(DELAY),default)
export EXPECTED_DELAY = $(if $(DELAY),$(DELAY),50)
export PYTHONPATH := $(CURDIR)/../../..:$(PYTHONPATH)
include $(shell cocotb-config --makefiles)/Makefile.sim
