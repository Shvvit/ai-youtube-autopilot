# ASTRA FPGA OS — Tang Nano 20K

This directory contains the experimental FPGA companion for the AI YouTube Autopilot bot. It is intentionally isolated from the Python video-production pipeline.

## Goal

Turn a Sipeed Tang Nano 20K into a small, independently bootable RISC-V-based controller for the ASTRA project. The FPGA is intended for deterministic hardware tasks and a future command/status link to the bot; it is **not** an AI inference accelerator.

## Development stages

1. **LED hardware proof (current):** a portable SystemVerilog LED sequencer and a simulator test.
2. **Board integration:** verify the exact Tang Nano 20K revision, clock source, reset polarity, LED pin assignments and Gowin project settings against the official board files before adding pin constraints.
3. **CPU + SoC:** integrate a small RISC-V core, on-chip RAM, timer, UART and a documented memory map.
4. **Boot/runtime:** add a minimal monitor and a small kernel/shell.
5. **Storage/display:** investigate microSD and HDMI only after the core is stable.
6. **ASTRA link:** define a versioned, checksummed UART protocol between the FPGA and a trusted bot-side adapter.

## Current proof

`rtl/astra_led_engine.sv` cycles a single active bit across six LED outputs. The divider is parameterized so the same module can be tested quickly in simulation and slowed down for a physical board clock.

Run the simulation with Icarus Verilog:

```sh
make test
```

## Important hardware notes

- The Tang Nano 20K uses a Gowin GW2AR-18 FPGA. The exact board pin constraints must come from the matching official Sipeed board example/revision; do not guess package pins.
- The USB debugger interface is not the FPGA's UART console by itself. JTAG programming and UART communication are separate functions.
- A microSD card does not automatically make the FPGA boot an operating system. The FPGA configuration image and any software storage/bootloader are separate concerns.
- A browser-based Android workflow is not yet verified. Simulation in GitHub Actions does not program the physical board.

## Design rules

- Keep this subsystem independent of the Shorts pipeline.
- Prefer open, reproducible simulation tools.
- Do not add paid services or require the owner's PC as a runtime host.
- Every hardware milestone needs a simulation test and, once board access is available, a physical verification record.
