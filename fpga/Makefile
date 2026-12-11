IVERILOG ?= iverilog
VVP ?= vvp
BUILD_DIR ?= build

.PHONY: test clean

test:
	mkdir -p $(BUILD_DIR)
	$(IVERILOG) -g2012 -Wall -s tb_astra_led_engine -o $(BUILD_DIR)/astra_led_engine.vvp rtl/astra_led_engine.sv sim/tb_astra_led_engine.sv
	$(VVP) $(BUILD_DIR)/astra_led_engine.vvp

clean:
	rm -rf $(BUILD_DIR)
