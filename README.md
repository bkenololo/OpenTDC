# OpenTDC

An open-source ring oscillator-based time-to-digital converter (TDC) targeting the IHP SG13G2 130 nm BiCMOS technology.

Developed for the SMACD 2027 design competition.

## Overview

OpenTDC explores the design and implementation of a coarse–fine time-to-digital converter using an open-source mixed-signal ASIC design flow.

The project combines a ring oscillator-based timing core with digital timestamp acquisition, phase decoding, and calibration to measure time intervals with picosecond-scale resolution.

## Design Objectives

| Parameter              | Initial Target                        |
| ---------------------- | ------------------------------------- |
| Technology             | IHP SG13G2 (130 nm)                   |
| Architecture           | Ring oscillator-based coarse–fine TDC |
| Ring oscillator stages | 9                                     |
| Nominal resolution     | 50 ps                                 |
| Measurement precision  | 30 ps                                 |
| Measurement range      | 1 µs                                  |
| Design flow            | Open-source mixed-signal ASIC         |

These specifications are preliminary design targets and are subject to behavioural modelling, circuit characterization, and physical verification.

## Development Scope

- Mathematical and behavioural modelling
- Ring oscillator and analog timing circuit design
- Digital timestamp acquisition and reconstruction
- Phase decoding and calibration
- Functional and statistical verification
- Digital and analog physical implementation
- Post-layout characterization
- Mixed-signal system integration

## Repository Structure

```text
OpenTDC/
├── environment/    # Toolchain setup and validation
├── docs/           # Specifications and architecture
├── models/         # Behavioural and mathematical models
├── rtl/            # Digital hardware design
├── analog/         # Analog circuit design
├── verification/   # Testbenches and verification
├── physical/       # Physical implementation
├── integration/    # Mixed-signal integration
├── results/        # Characterization results
├── scripts/        # Automation and reproducibility
├── submission/     # Competition materials
├── .gitignore
└── README.md
```

## Toolchain

| Category                | Tools                             |
| ----------------------- | --------------------------------- |
| Development environment | Docker, IIC-OSIC-TOOLS            |
| Process design kit      | IHP Open PDK (SG13G2)             |
| Behavioural modelling   | Python, NumPy, SciPy, Matplotlib  |
| RTL design              | SystemVerilog                     |
| Digital verification    | Cocotb, Verilator, Icarus Verilog |
| Synthesis               | Yosys                             |
| Physical implementation | LibreLane, OpenROAD               |
| Analog design           | Xschem, ngspice                   |
| Layout and verification | KLayout, Magic, Netgen            |
| Parasitic extraction    | Magic, KPEX                       |

Detailed installation instructions, version requirements, and validation procedures are maintained in the `environment/` directory.

## Team

Developed by a team of five hungry undergraduate electrical engineering students from Institut Teknologi Bandung (ITB)

1. Benedictus Kenneth Setiadi
2. I Ketut Satya Adnyana
3. Muhammad Azka Rahadian
4. Thoriq Al Maududi
5. Yozia Gedalya Marcho Ginting

## License

License to be determined prior to public release.

---

OpenTDC — SMACD 2027
