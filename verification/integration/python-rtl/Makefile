SIM = icarus
TOPLEVEL_LANG = verilog
ROOT = $(abspath ../../..)
$(if $(wildcard ref/models),,$(shell mkdir -p ref && git -c safe.directory=$(ROOT) -C $(ROOT) archive 6bda834 models | tar -x -C ref))

VERILOG_SOURCES = $(CURDIR)/tb_python_rtl.sv $(ROOT)/models/rtl/ro_model.sv \
	$(wildcard $(ROOT)/rtl/core/*.sv) $(ROOT)/rtl/top/opentdc_core.sv
COMPILE_ARGS += -g2012
COCOTB_TOPLEVEL = tb_python_rtl
COCOTB_TEST_MODULES = test_python_rtl

export PYTHONPATH := $(CURDIR):$(CURDIR)/ref:$(PYTHONPATH)
export PYTHONDONTWRITEBYTECODE = 1

include $(shell cocotb-config --makefiles)/Makefile.sim
