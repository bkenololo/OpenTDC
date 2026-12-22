# Toolchain Versions and Reproducibility

This document records the initial development environment established for OpenTDC. It serves as the reference configuration for reproducing simulations, synthesis, physical implementation, and verification results.

**Baseline date:** 22 December 2026

## 1. Container Baseline

| Parameter           | Value                             |
| ------------------- | --------------------------------- |
| Toolchain           | IIC-OSIC-TOOLS                    |
| Docker image        | `hpretl/iic-osic-tools:2026.12`   |
| Image tag           | `2026.12`                         |
| Operating system    | Ubuntu 24.04.5 LTS (Noble Numbat) |
| Architecture        | x86_64                            |
| Container workspace | `/foss/designs`                   |
| Default Python      | 3.12.3                            |

### Docker Image Digest

```text
sha256:2a21dd4f866df8b10a2ec1754348306339087e0315be6b7915a699a2aa869c19
```

### Immutable Image Reference

```text
hpretl/iic-osic-tools@sha256:2a21dd4f866df8b10a2ec1754348306339087e0315be6b7915a699a2aa869c19
```

### Launcher Repository Revision

```text
50f397eb4819278ac4127fbc5d689ad659401dbd
```

### Upstream Repository

https://github.com/iic-jku/IIC-OSIC-TOOLS

The container image defines the primary reference environment for ASIC development. The image digest provides a more precise reproducibility identifier than the image tag alone.

Changes to the image or launcher revision must be documented and validated before adoption.

## 2. Process Design Kit

| Parameter             | Value                   |
| --------------------- | ----------------------- |
| Foundry               | IHP                     |
| Technology            | SG13G2                  |
| Process               | 130 nm SiGe BiCMOS      |
| PDK identifier        | `ihp-sg13g2`            |
| Standard-cell library | `sg13g2_stdcell`        |
| PDK root              | `/foss/pdks`            |
| PDK path              | `/foss/pdks/ihp-sg13g2` |

### PDK Revision

```text
141fa84d3efdc1e6e65236e1896f7f1b0ed2bc02
```

### Upstream Repository

https://github.com/IHP-GmbH/IHP-Open-PDK

### Environment Variables

```bash
PDK=ihp-sg13g2
PDK_ROOT=/foss/pdks
PDKPATH=/foss/pdks/ihp-sg13g2
STD_CELL_LIBRARY=sg13g2_stdcell
```

### Available Standard-Cell Timing Corners

| Corner                | Process | Voltage | Temperature |
| --------------------- | ------- | ------: | ----------: |
| `nom_fast_1p32V_m40C` | FF      |  1.32 V |      -40 °C |
| `nom_fast_1p65V_m40C` | FF      |  1.65 V |      -40 °C |
| `nom_slow_1p08V_125C` | SS      |  1.08 V |      125 °C |
| `nom_slow_1p35V_125C` | SS      |  1.35 V |      125 °C |
| `nom_typ_1p20V_25C`   | TT      |  1.20 V |       25 °C |
| `nom_typ_1p50V_25C`   | TT      |  1.50 V |       25 °C |

These corners describe available standard-cell characterization data. They do not establish the final operating voltage or analog characterization requirements of OpenTDC.

## 3. Container EDA Tools

The following versions were obtained from executable version checks inside the reference container.

### 3.1 Digital Design and Verification

| Tool           | Runtime Version             | Purpose                            |
| -------------- | --------------------------- | ---------------------------------- |
| Yosys          | 0.71                        | Logic synthesis                    |
| Verilator      | 5.054                       | RTL linting and simulation         |
| Icarus Verilog | 14.0 development            | RTL and gate-level simulation      |
| Cocotb         | 2.1.0                       | Python-based hardware verification |
| GTKWave        | 4.0.0-prealpha (e40ba79)    | Waveform visualization             |
| LibreLane      | 3.1.0.dev8                  | RTL-to-GDS implementation          |
| OpenROAD       | 26Q4-3689-gd8cef75187-dirty | Physical implementation            |
| OpenSTA        | 3.2.0                       | Static timing analysis             |

### 3.2 Analog Design and Physical Verification

| Tool    | Runtime Version | Purpose                       |
| ------- | --------------- | ----------------------------- |
| Xschem  | 3.4.8RC         | Schematic capture             |
| ngspice | 47              | Circuit simulation            |
| KLayout | 0.30.14         | Layout, DRC and LVS           |
| Magic   | 8.3.715         | Layout, DRC and extraction    |
| Netgen  | 1.5.336         | LVS                           |
| KPEX    | 0.15.0          | Parasitic extraction workflow |
| CACE    | 2.13.0          | Circuit characterization      |

The installed ngspice executable includes the KLU direct linear solver.

### 3.3 Python Runtime Distinction

| Runtime                                            | Version |
| -------------------------------------------------- | ------- |
| Container default `python3`                        | 3.12.3  |
| Python reported during reference Cocotb regression | 3.12.12 |
| Container Cocotb                                   | 2.1.0   |

Individual EDA tools may use separate Python environments. The default container Python version should not be assumed to represent every tool-specific runtime.

### 3.4 Runtime Versions versus PDK Metadata

Some tool versions recorded in the PDK metadata differ from the installed container executables.

| Tool    | PDK Metadata | Container Runtime |
| ------- | ------------ | ----------------- |
| Xschem  | 3.4.8RC      | 3.4.8RC           |
| ngspice | 43           | 47                |
| KLayout | 0.30.5       | 0.30.14           |
| Magic   | 8.3.589      | 8.3.715           |

Runtime versions are used when documenting experimental results. Differences from PDK metadata are not automatically considered compatibility failures.

Compatibility is evaluated through functional environment validation.

## 4. Host Python Environment

Python-based behavioural modelling and data analysis are performed in an isolated host virtual environment.

| Component | Version |
| --------- | ------- |
| Python    | 3.12.16 |
| uv        | 0.13.6  |

### Direct Python Dependencies

| Package    | Version |
| ---------- | ------- |
| NumPy      | 2.5.5   |
| SciPy      | 1.18.1  |
| Matplotlib | 3.11.2  |
| pandas     | 3.1.2   |
| SymPy      | 1.14.0  |
| Cocotb     | 2.0.1   |
| pytest     | 9.2.0   |
| pytest-cov | 7.1.0   |

The complete Python dependency list, including transitive dependencies, is maintained separately in `requirements-lock.txt`.

Host and container Python environments are independent. In particular, the host and container Cocotb versions differ and should not be assumed to be interchangeable without validation.

## 5. Reference Host Configuration

The following configuration describes the machine used during initial environment validation. It is not a mandatory hardware specification for all contributors.

### 5.1 Hardware

| Component         | Configuration             |
| ----------------- | ------------------------- |
| Machine           | Lenovo ThinkPad T14 Gen 2 |
| CPU architecture  | x86_64                    |
| Logical CPU cores | 8                         |
| System memory     | Approximately 15 GiB      |
| Configured swap   | 8 GiB                     |

### 5.2 Host Software

| Tool             | Version                               |
| ---------------- | ------------------------------------- |
| Operating system | Ubuntu 26.04.1 LTS (Resolute Raccoon) |
| Docker           | 29.1.3                                |
| Git              | 2.53.0                                |
| System Python    | 3.14.4                                |
| Neovim           | 0.12.5                                |
| Verilator        | 5.032                                 |
| Icarus Verilog   | 12.0                                  |
| Yosys            | 0.52                                  |
| GTKWave          | 3.3.126                               |

Native host EDA installations are supplementary. Container versions take precedence for reproducible ASIC implementation and verification.

The choice of text editor is not a project dependency.

## 6. Reference Design

Initial toolchain validation uses the IHP SG13G2 analog and mixed-signal chip template.

| Parameter         | Value                          |
| ----------------- | ------------------------------ |
| Repository        | `ihp-sg13g2-ams-chip-template` |
| Digital reference | Counter macro                  |
| Analog reference  | Inverter macro                 |

### Repository Revision

```text
789d094e184f52d6728344f447fc4fc481df35e9
```

### Upstream Repository

https://github.com/iic-jku/ihp-sg13g2-ams-chip-template

The reference design is maintained outside the OpenTDC repository.

Local compatibility adjustments required to execute the reference design are documented in `TROUBLESHOOTING.md`. The upstream Git revision identifies the base reference design and does not include these local adjustments.

## 7. Version Verification Commands

### 7.1 Host Environment

```bash
cat /etc/os-release
uname -m
docker --version
git --version
python3 --version
uv --version
nvim --version
```

### 7.2 Docker Image

```bash
docker image inspect hpretl/iic-osic-tools:2026.12 \
    --format '{{json .RepoDigests}}'
```

### 7.3 Container Environment

```bash
cat /etc/os-release
uname -m
python3 --version
cocotb-config --version
```

### 7.4 Digital EDA Tools

```bash
yosys -V
verilator --version
iverilog -V
librelane --version
openroad -version
sta -version
xvfb-run -a gtkwave -V
```

### 7.5 Analog EDA Tools

```bash
xschem --version
ngspice --version
klayout -v
magic --version
netgen -batch </dev/null
kpex --version
cace --version
```

GTKWave may require a working graphical display even when requesting version information. A temporary virtual X server provided by `xvfb-run` was successfully used to retrieve its version.

This workaround does not establish interactive GUI functionality.

## 8. Version Management Policy

- The container image digest and PDK revision define the shared ASIC development baseline.
- Host Python dependencies are managed separately using a pinned dependency list.
- Tool upgrades must not be introduced silently.
- Runtime executable versions take precedence over version information contained in PDK metadata.
- Changes to the environment baseline require relevant regression tests.
- Characterization and implementation results should identify the environment revision used to produce them.
- The original PDK installation must not be modified to resolve project-specific compatibility issues.
- Local modifications to reference designs must be documented separately from their upstream Git revisions.

## 9. Baseline Limitations

The initial environment is intended for design development and verification.

Reference-design validation does not establish fabrication readiness, complete mixed-signal verification, or manufacturing signoff.

Outstanding environment limitations include interactive GUI connectivity, a discrepancy between Magic and KLayout DRC results, and incomplete post-layout transient simulation and mixed-signal integration validation.

Further details are recorded in `VALIDATION.md` and `TROUBLESHOOTING.md`.
