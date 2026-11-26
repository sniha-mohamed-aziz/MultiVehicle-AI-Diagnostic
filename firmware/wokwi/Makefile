# Host-side checks for the Virtual ECU (no ESP32 toolchain, no network, no PlatformIO required).
#   make test         ECU physics + fault injection + CLI + JSON contract unit tests
#   make check-main   type-check src/main.cpp against a host Arduino stub (NOT a substitute for `pio run`)
#   make diagram      cross-check diagram.json against include/config.h pins
#   make all          everything above
CXX ?= g++
CXXFLAGS = -std=c++11 -Wall -Wextra -Werror -O1 -Iinclude
B = /tmp/vecu_build

all: test check-main diagram

$(B):
	mkdir -p $(B)

test: $(B)
	$(CXX) $(CXXFLAGS) test/native/test_ecu.cpp src/ecu_model.cpp -o $(B)/test_ecu -lm
	$(B)/test_ecu

check-main: $(B)
	$(CXX) $(CXXFLAGS) -Itest/stubs src/main.cpp src/ecu_model.cpp test/stubs/arduino_stub.cpp -o $(B)/main_harness -lm
	$(B)/main_harness "start|mode idle|fault misfire|status" 6 | head -12

sim: $(B)
	$(CXX) $(CXXFLAGS) src/ecu_model.cpp tools/sim_native.cpp -o $(B)/sim_native -lm
	@echo "built $(B)/sim_native"

diagram:
	python3 tools/check_diagram.py

.PHONY: all test check-main sim diagram
