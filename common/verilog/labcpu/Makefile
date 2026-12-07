
COMPILER=iverilog
INTERPRETER=vvp
SIMULATOR=gtkwave
FLAGS=-Wall -Winfloop

# TODO: use the command line to pass the following parameters
TOP_MODULE=cpu_debugger
CONTROL_UNIT ?= control_unit.v
OTHER_SOURCES=alu.v bus.v cpu.v cram.v state_display.v
RAM_DATA_FILE=cram.data
MEMORY_SOURCES=../memory/block_ram.v ../memory/block_dpram.v ../memory/register.v ../memory/regfile.v
CORE_SOURCES=../core/clock_divider.v ../core/debouncer.v ../core/led7hex.v ../core/otp_button.v

# compute the filenames
TOP_MODULE_FILE=$(TOP_MODULE).v
TOP_SIM_MODULE_FILE=test_${TOP_MODULE}.v
TOP_MODULE_BIN=$(TOP_MODULE).vvp

all: build

build:
	$(COMPILER) $(FLAGS) $(TOP_MODULE_FILE) $(TOP_SIM_MODULE_FILE) $(OTHER_SOURCES) $(CONTROL_UNIT) $(MEMORY_SOURCES) $(CORE_SOURCES) -o $(TOP_MODULE_BIN)
	@echo "Build completed"

run: build
	$(INTERPRETER) $(TOP_MODULE_BIN)

clean:
	rm -f $(TOP_MODULE_BIN) tui_tb.vvp *.tui.vvp

vivado:
	vivado -mode batch -source tcl_files/vivado.tcl

clean_vivado:
	rm -rf vivado*
	rm -rf build_project
	rm -rf .Xil

.PHONY: tui check-tui watch-mem tui_tb.vvp
%.tui.vvp: %.v tui_tb.v $(OTHER_SOURCES) $(MEMORY_SOURCES)
	$(COMPILER) $(FLAGS) -DDEBUG -DRESET_FILE='"cd.init"' -s tui_tb -o $@ $^

tui_tb.vvp: $(CONTROL_UNIT:.v=.tui.vvp)
	cp $< $@

tui: $(CONTROL_UNIT:.v=.tui.vvp) $(RAM_DATA_FILE)
	python3 tui.py $(CONTROL_UNIT) $(INTERPRETER) $<

check-tui: $(CONTROL_UNIT:.v=.tui.vvp)
	python3 -B test_tui.py $(CONTROL_UNIT) $(INTERPRETER) $<

watch-mem:
	python3 ../../../chapters/rhdl/cd-rhdl/watch_mem.py
