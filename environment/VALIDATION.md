# Development Environment Validation

## 1. Purpose

This document records the functional validation of the OpenTDC development environment before project-specific circuit and RTL implementation.

The objective is to establish that the selected open-source toolchain can execute the principal stages of a mixed-signal ASIC development workflow targeting IHP SG13G2.

Validation is performed using existing reference designs to distinguish toolchain compatibility issues from defects introduced during OpenTDC development.

**Baseline date:** 22 December 2026

The corresponding toolchain versions, container image digest, and PDK revision are documented in [VERSIONS.md](VERSIONS.md).

## 2. Validation Methodology

The environment is evaluated through incremental functional tests rather than executable availability checks alone.

The validation sequence consists of:

1. Host environment and Python dependency verification.
2. Container initialization and workspace verification.
3. PDK availability and configuration verification.
4. Digital RTL simulation and verification.
5. Digital synthesis and physical implementation.
6. Static timing analysis and gate-level simulation.
7. Analog schematic netlisting and simulation.
8. Analog physical verification.
9. Parasitic extraction.
10. Post-layout simulation and mixed-signal integration.

### 2.1 Result Classification

| Status      | Definition                                                      |
| ----------- | --------------------------------------------------------------- |
| PASS        | The executed procedure satisfied its stated acceptance criteria |
| PARTIAL     | The procedure completed, but additional validation is required  |
| DISCREPANCY | Different verification procedures produced inconsistent results |
| BLOCKED     | Execution could not proceed because of an identified issue      |
| DEFERRED    | Validation was intentionally postponed                          |
| NOT TESTED  | The procedure has not been executed                             |

A successful reference-design test does not establish the correctness of the OpenTDC implementation.

## 3. Reference Design

| Parameter               | Value                                      |
| ----------------------- | ------------------------------------------ |
| Repository              | ihp-sg13g2-ams-chip-template               |
| Upstream revision       | `789d094e184f52d6728344f447fc4fc481df35e9` |
| Technology              | IHP SG13G2                                 |
| Digital reference macro | counter_top                                |
| Analog reference macro  | inverter_top                               |

Upstream repository:

https://github.com/iic-jku/ihp-sg13g2-ams-chip-template

The reference design is maintained separately from the OpenTDC repository.

Local compatibility adjustments are documented in [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

Unless otherwise stated, reference-design commands in this document are executed inside the Docker container from:

```bash
cd /foss/designs/ihp-sg13g2-ams-chip-template
```

## 4. Host Environment Validation

### 4.1 Host Resources

| Parameter                  | Observed Configuration |
| -------------------------- | ---------------------- |
| Architecture               | x86_64                 |
| Logical CPU cores          | 8                      |
| System memory              | Approximately 15 GiB   |
| Configured swap            | 8 GiB                  |
| Docker CPU cgroup limit    | Unrestricted           |
| Docker memory cgroup limit | Unrestricted           |

Resource availability was sufficient to complete the executed reference-design tests.

This does not establish minimum resource requirements for the final OpenTDC implementation.

### 4.2 Python Environment

The host Python environment was created using uv and Python 3.12.16.

Validation command:

```bash
source ~/Projects/OpenTDC/.venv/bin/activate

python --version
uv pip check
```

The following packages were successfully imported:

- NumPy
- SciPy
- Matplotlib
- pandas
- SymPy
- Cocotb
- pytest
- pytest-cov

Dependency consistency checks completed successfully.

**Result: PASS**

Host-native Cocotb integration with an HDL simulator has not been independently validated. The functional Cocotb regressions documented below were executed inside the container.

## 5. Container and Workspace Validation

### 5.1 Container Identity

Validation commands:

```bash
whoami
id
```

The container was configured to use the same numeric UID and GID as the host user.

Reference configuration:

| Parameter | Value |
| --------- | ----- |
| UID       | 1000  |
| GID       | 1000  |

**Result: PASS**

### 5.2 Workspace Mount

Validation commands:

```bash
cd /foss/designs/OpenTDC

pwd
ls -la
git status

test -w . && echo "Workspace is writable"
```

The project repository was accessible from both the host and container.

Files created on the host were visible inside the container through the bind-mounted workspace.

**Result: PASS**

### 5.3 Tool Availability

The following executables were confirmed available:

```text
yosys
openroad
sta
librelane
verilator
iverilog
gtkwave
xschem
ngspice
klayout
magic
netgen
cace
kpex
python3
sak-drc.sh
sak-lvs.sh
sak-pex.sh
```

Runtime versions are documented in `VERSIONS.md`.

**Result: PASS — executable availability only**

## 6. PDK Validation

### 6.1 Technology Configuration

The following configuration was verified:

```text
PDK=ihp-sg13g2
PDK_ROOT=/foss/pdks
PDKPATH=/foss/pdks/ihp-sg13g2
STD_CELL_LIBRARY=sg13g2_stdcell
```

### 6.2 Technology Files

The following categories of PDK files were confirmed available:

| File Category                          | Availability |
| -------------------------------------- | ------------ |
| Technology LEF                         | Confirmed    |
| Standard-cell LEF                      | Confirmed    |
| Standard-cell GDS                      | Confirmed    |
| Standard-cell Liberty                  | Confirmed    |
| Verilog cell models                    | Confirmed    |
| UDP simulation models                  | Confirmed    |
| SPICE models and netlists              | Confirmed    |
| CDL netlists                           | Confirmed    |
| Analog schematic libraries             | Confirmed    |
| Physical verification technology files | Confirmed    |

Six nominal standard-cell timing corners were identified.

Liberty timing libraries are distributed in compressed `.lib.gz` format in the reference environment.

No installed PDK files were modified during validation.

**Result: PASS**

## 7. Digital RTL Validation

### 7.1 Reference Design

The digital reference design is an 8-bit counter macro.

The design exercises sequential logic, combinational logic, reset behaviour, enable control, and counter rollover.

### 7.2 RTL Linting

Command:

```bash
make -C macros/counter lint-verilog-all
```

The counter RTL and top-level wrapper were checked using Verilator.

The linting procedure completed successfully.

**Result: PASS**

### 7.3 Verilog Functional Simulation

Command:

```bash
make -C macros/counter sim-rtl-verilog
```

The reference Verilog testbench was executed using Icarus Verilog.

The simulation completed successfully and generated a VCD waveform file.

**Result: PASS**

### 7.4 Cocotb RTL Regression

Command:

```bash
make -C macros/counter sim-rtl-cocotb
```

The regression exercised the following behaviours:

| Test             | Result |
| ---------------- | ------ |
| Reset behaviour  | PASS   |
| Counter disabled | PASS   |
| Counter enabled  | PASS   |
| Counter rollover | PASS   |

| Metric                                | Observed Result |
| ------------------------------------- | --------------: |
| Tests executed                        |               4 |
| Tests passed                          |               4 |
| Tests failed                          |               0 |
| Simulation duration                   |         5902 ns |
| Cocotb version                        |           2.1.0 |
| Python runtime reported by regression |         3.12.12 |

**Result: PASS**

The tests establish functional execution of the reference counter. They do not establish exhaustive verification or coverage of the future OpenTDC RTL.

## 8. Digital Physical Implementation

### 8.1 Implementation Configuration

| Parameter                | Configuration           |
| ------------------------ | ----------------------- |
| Design                   | counter_top             |
| Implementation flow      | LibreLane Classic       |
| Technology               | IHP SG13G2              |
| Standard-cell library    | sg13g2_stdcell          |
| Clock period             | 20 ns                   |
| Target clock frequency   | 50 MHz                  |
| Die dimensions           | 200 × 100 µm            |
| Die area                 | 20,000 µm²              |
| Target placement density | 40%                     |
| Clock tree synthesis     | Enabled                 |
| Magic DRC                | Enabled                 |
| PDN configuration        | Single-layer PDN option |

The reference design uses a nominal 1.50 V typical timing corner as its default.

This configuration is specific to the reference counter and is not the finalized OpenTDC implementation configuration.

### 8.2 Initial Compatibility Failure

The first physical implementation attempt encountered configuration compatibility issues involving:

- Compressed Liberty timing libraries.
- Deprecated LibreLane configuration keys.

The issues were resolved through local changes to the reference macro configuration.

No PDK files were modified.

The exact changes are documented in `TROUBLESHOOTING.md`.

### 8.3 Physical Implementation Execution

After applying the compatibility adjustments:

```bash
time make -C macros/counter librelane-magicdrc
```

The flow completed successfully.

The executed flow included synthesis, floorplanning, placement, clock tree synthesis, routing, extraction, timing analysis, and configured physical verification.

**Result: PASS**

### 8.4 Synthesis Results

| Metric                      | Observed Result |
| --------------------------- | --------------: |
| Total synthesized cells     |              45 |
| Sequential cells            |               8 |
| Total synthesized cell area |     743.904 µm² |
| Sequential cell area        |    391.9104 µm² |
| Sequential area fraction    |          52.68% |

#### Synthesized Cell Distribution

| Standard Cell | Quantity |
| ------------- | -------: |
| dfrbpq        |        8 |
| a21oi_1       |        4 |
| and2_1        |        2 |
| buf_4         |        1 |
| inv_1         |        2 |
| nand2_1       |        2 |
| nand3_1       |        2 |
| nand4_1       |        2 |
| nor2_1        |        2 |
| o21ai_1       |        4 |
| or3_1         |        4 |
| tiehi         |        8 |
| xnor2_1       |        1 |
| xor2_1        |        3 |
| Total         |       45 |

Cell names are presented without the common standard-cell library prefix.

### 8.5 Post-Implementation Results

| Metric                          | Observed Result |
| ------------------------------- | --------------: |
| Total physical instances        |            1027 |
| Filler cells                    |             949 |
| Non-filler standard cells       |              78 |
| Sequential cells                |               8 |
| Multi-input combinational cells |              34 |
| Timing repair buffers           |              30 |
| Hold repair buffers             |              20 |
| Setup repair buffers            |               0 |
| Clock buffers                   |               3 |
| Core area                       |    12,802.4 µm² |
| Non-filler standard-cell area   |     1279.15 µm² |
| Filler cell area                |    11,523.3 µm² |
| Reported core utilization       |         9.9915% |

The reported non-filler standard-cell area increased by approximately 72% relative to the synthesized cell area.

Physical implementation introduces additional cells for clock distribution, timing repair, buffering, and other physical requirements.

The reported utilization excludes filler cells.

The target placement density and final reported utilization represent different implementation metrics and should not be interpreted as equivalent.

### 8.6 Physical Verification

| Check                        | Observed Result           |
| ---------------------------- | ------------------------- |
| Magic DRC                    | 0 violations              |
| Configured LVS               | 0 errors                  |
| Layout XOR                   | PASS                      |
| KLayout DRC                  | Not executed in this flow |
| Formal equivalence using EQY | Not executed              |

**Result: PASS for executed checks**

The result is limited to the checks enabled by the reference implementation configuration.

### 8.7 Generated Implementation Artifacts

The physical implementation produced the following artifact categories:

- GDS layout
- LEF abstract
- Liberty timing models
- Synthesized and physical Verilog netlists
- SPEF parasitic data
- SDF timing data
- SPICE netlists
- DEF physical design data
- OpenDB implementation database
- Implementation reports
- Layout render images

The existence of generated artifacts was verified.

Artifact generation alone does not establish their suitability for every downstream verification procedure.

## 9. Static Timing Analysis

### 9.1 Timing Configuration

Post-routing static timing analysis was executed using the available six nominal standard-cell timing corners.

The reference clock period was 20 ns.

### 9.2 Multi-Corner Timing Results

| Timing Corner       | Setup Slack (ns) | Hold Slack (ns) |
| ------------------- | ---------------: | --------------: |
| nom_fast_1p32V_m40C |          14.9683 |          0.3842 |
| nom_fast_1p65V_m40C |          15.2207 |          0.2616 |
| nom_slow_1p08V_125C |          13.6711 |          1.0400 |
| nom_slow_1p35V_125C |          14.4212 |          0.6693 |
| nom_typ_1p20V_25C   |          14.5012 |          0.6222 |
| nom_typ_1p50V_25C   |          14.9338 |          0.4082 |

### 9.3 Worst-Case Results

| Metric                          | Observed Result     |
| ------------------------------- | ------------------- |
| Worst setup slack               | +13.6711 ns         |
| Worst setup corner              | nom_slow_1p08V_125C |
| Worst hold slack                | +0.2616 ns          |
| Worst hold corner               | nom_fast_1p65V_m40C |
| Setup violations                | 0                   |
| Hold violations                 | 0                   |
| Total negative slack            | 0                   |
| Reported slew violations        | 0                   |
| Reported capacitance violations | 0                   |

**Result: PASS for the reported timing checks**

### 9.4 Timing Analysis Limitations

The reference timing summary reported register-to-register setup timing as not applicable.

Consequently, the reported positive setup slack must not be used independently to establish the maximum operating frequency of the reference counter.

The executed timing analysis does not establish complete timing-path coverage.

Future OpenTDC timing validation must include explicit checks for:

- Clock definitions.
- Generated clocks.
- Clock domain crossings.
- Input and output timing constraints.
- Unconstrained paths.
- Register-to-register timing coverage.
- Timing exceptions.
- Setup and hold closure.

### 9.5 Preliminary Power and Power Integrity Results

| Metric           | Observed Estimate |
| ---------------- | ----------------: |
| Power            |           86.9 µW |
| VDD IR drop      |          0.473 mV |
| Reference corner | TT, 1.50 V, 25 °C |

These values are tool-generated estimates from the reference implementation.

Power activity assumptions and supply source locations were not independently validated.

The values must not be interpreted as measured silicon power or signoff-quality power integrity results.

## 10. Gate-Level Functional Simulation

### 10.1 Prepare Final Implementation Artifacts

Command:

```bash
make -C macros/counter copy-final
```

The generated implementation artifacts were copied into the reference macro's final output directory.

This target replaces the generated final directory. Existing manually retained artifacts should be protected before rerunning it.

### 10.2 Execute Gate-Level Regression

Command:

```bash
make -C macros/counter sim-gl-cocotb
```

The gate-level simulation was executed using the generated implementation netlist.

| Test             | RTL Result | Gate-Level Result |
| ---------------- | ---------- | ----------------- |
| Reset behaviour  | PASS       | PASS              |
| Counter disabled | PASS       | PASS              |
| Counter enabled  | PASS       | PASS              |
| Counter rollover | PASS       | PASS              |

| Metric              | Observed Result |
| ------------------- | --------------: |
| Tests executed      |               4 |
| Tests passed        |               4 |
| Tests failed        |               0 |
| Simulation duration |         5902 ns |

**Result: PASS**

The gate-level regression reproduced the tested RTL behaviours.

SDF-annotated timing simulation and formal equivalence were not established by this procedure.

## 11. Analog Schematic Simulation

### 11.1 Reference Circuit

The analog reference design consists of inverter circuits and a multi-inverter top-level layout.

The reference circuit exercises:

- Xschem schematic netlisting.
- IHP SG13G2 transistor models.
- ngspice circuit simulation.
- Custom layout verification.
- Parasitic extraction.

### 11.2 DC Simulation

Command:

```bash
time make -C macros/inverter sim-xschem TB=inverter_tb_dc_vout
```

Xschem generated the simulation netlist in batch mode.

The resulting netlist was simulated using ngspice.

| Parameter                | Observed Result       |
| ------------------------ | --------------------- |
| Analysis type            | DC                    |
| Simulation temperature   | 27 °C                 |
| Number of DC data points | 1501                  |
| Raw simulation output    | Generated             |
| Execution time           | Approximately 0.494 s |

A measurement named `vgsp_at_vcm` returned 0.745059.

The physical interpretation of this measurement was not independently established during environment validation.

**Result: PASS**

### 11.3 GUI Limitation

Xschem reported that the X server connection could not be established and continued in text-only mode.

The batch netlisting and simulation procedure completed successfully despite this warning.

Interactive schematic editing remains separately unverified.

## 12. Analog Physical Verification

### 12.1 Reference Layout

The analog physical verification tests use the upstream `inverter_top` layout.

The original reference GDS was retained without geometry modifications during the executed verification procedures.

### 12.2 KLayout Verification

Command:

```bash
time make -C macros/inverter klayout-verify CELL=inverter_top
```

The procedure executed KLayout DRC, KLayout LVS, and the configured parasitic extraction workflow.

| Check                | Observed Result |
| -------------------- | --------------- |
| KLayout DRC          | 0 violations    |
| KLayout LVS          | Netlists match  |
| LVS warnings         | 0               |
| LVS errors           | 0               |
| Strict port matching | Enabled         |
| Parasitic extraction | Completed       |

**Result: PASS**

The result applies to the configured reference verification flow and rule deck.

### 12.3 Initial Magic DRC Failure

Command:

```bash
make -C macros/inverter magic-verify CELL=inverter_top
```

The initial execution failed because the reference Makefile supplied a wildcard flattening pattern that matched the top-level layout cell.

The installed verification wrapper rejected this configuration to prevent the top-level cell from being flattened away.

This was identified as a reference-flow compatibility issue rather than a circuit simulation failure.

### 12.4 Magic DRC Workaround

From the inverter macro directory:

```bash
cd /foss/designs/ihp-sg13g2-ams-chip-template/macros/inverter
```

Execute:

```bash
time sak-drc.sh -d -m \
    -f "inverter" \
    -f "nmos" \
    -f "pmos" \
    -f "Via" \
    -f "via_stack*" \
    -w verification/drc \
    layout/inverter_top.gds
```

The explicit flattening patterns avoid matching the top-level `inverter_top` cell.

Magic DRC completed its checking procedure and reported four markers associated with rule NBL.d.

| Rule  | Description                                | Reported Markers |
| ----- | ------------------------------------------ | ---------------: |
| NBL.d | Deep N-well spacing to N-well below 2.2 µm |                4 |

The reported marker count does not necessarily represent four independent physical defects.

### 12.5 Flattening Diagnostics

Additional Magic DRC procedures were executed using different flattening configurations.

| Configuration                 | Reported NBL.d Markers |
| ----------------------------- | ---------------------: |
| Explicit subcell flattening   |                      4 |
| Default hierarchical checking |                      4 |
| PDK-defined flattening        |                      4 |
| Via-only flattening           |                      4 |

All configurations reported markers at the same locations.

The discrepancy was therefore not eliminated by changing the tested flattening configurations.

### 12.6 DRC Rule Implementation Discrepancy

| Verification Engine | Observed Result  |
| ------------------- | ---------------- |
| KLayout             | 0 DRC violations |
| Magic               | 4 NBL.d markers  |

Both verification procedures operated on the same reference layout.

Inspection of the PDK rule implementations identified differences in the treatment of deep N-well and N-well spacing.

The KLayout implementation includes connectivity-aware and P-well-related geometric operations. The Magic implementation uses a spacing rule between its derived deep N-well and N-well layer types.

These implementation differences provide a possible explanation for the inconsistent results. The exact cause has not been conclusively established.

The Magic markers have not been classified as false positives or waived.

**Result: DISCREPANCY — unresolved**

No reference layout geometry or installed PDK rules were modified to eliminate the reported markers.

### 12.7 Magic and Netgen LVS

Command:

```bash
make magic-lvs CELL=inverter_top
```

The configured LVS procedure completed successfully.

| Metric                                    | Observed Result |
| ----------------------------------------- | --------------: |
| Extracted NMOS instances before merging   |              88 |
| Extracted PMOS instances before merging   |              88 |
| Schematic NMOS instances before merging   |               8 |
| Schematic PMOS instances before merging   |               8 |
| Equivalent NMOS instances after reduction |               5 |
| Equivalent PMOS instances after reduction |               5 |
| Equivalent nets                           |              10 |
| Matching external ports                   |              10 |

Netgen reported that the circuits matched uniquely.

Parallel transistor reduction accounts for the differences between the initial extracted and schematic device counts.

The installed verification wrapper automatically excluded the `mm_ok` property from comparison.

This exclusion was part of the configured verification procedure and was not manually introduced during validation.

**Result: PASS for the configured LVS comparison**

The result does not independently validate the excluded device property.

## 13. Parasitic Extraction

### 13.1 Extraction Configuration

The full resistance-capacitance extraction mode was selected.

| Parameter            | Configuration |
| -------------------- | ------------- |
| Extraction mode      | 3             |
| Extraction type      | Full RC       |
| Resistance threshold | 10,000 mΩ     |
| Minimum resistance   | 1000 mΩ       |
| Minimum delay        | 1 ps          |

The direct Magic extraction output additionally reported a capacitance threshold of 0.01 fF.

### 13.2 KPEX Extraction

The configured KPEX procedure was executed as part of the KLayout verification target.

Generated artifact:

```text
macros/inverter/netlist/pex/inverter_top_klayout_pex_3.spice
```

The reference Makefile configures KPEX to use its Magic extraction backend.

Consequently, this procedure is not an independent extraction engine comparison against Magic.

### 13.3 Direct Magic Extraction

From the inverter macro directory:

```bash
time make magic-pex CELL=inverter_top EXT_MODE=3
```

Generated artifact:

```text
macros/inverter/netlist/pex/inverter_top_magic_pex_3.spice
```

The generated netlist was confirmed to be updated.

The artifact contained the extracted resistance and capacitance network and transistor instances.

### 13.4 Extracted Netlist Comparison

| Metric                      | KPEX Workflow | Direct Magic |
| --------------------------- | ------------: | -----------: |
| Resistor entries            |           405 |          405 |
| Capacitor entries           |            24 |           24 |
| Transistor instance entries |           176 |          176 |
| External ports              |            10 |           10 |
| Netlist lines               |           609 |          611 |

Both extracted netlists used the following subcircuit port order:

```spice
.subckt inverter_top_pex VDD vin4 vout4 VSS vin3 vout3 vin2 vout2 vout1 vin1
```

An initial textual comparison identified differences in the ordering of extracted capacitor entries.

The observed element counts and port ordering were consistent.

Complete canonicalized netlist equivalence and electrical equivalence were not independently established.

### 13.5 Extraction Acceptance

| Check                               | Result                   |
| ----------------------------------- | ------------------------ |
| KPEX netlist generation             | PASS                     |
| Direct Magic netlist generation     | PASS — artifact verified |
| External port ordering              | PASS                     |
| Extracted element count consistency | PASS                     |
| Independent extractor comparison    | NOT TESTED               |
| Complete netlist equivalence        | NOT ESTABLISHED          |
| Post-layout electrical validation   | DEFERRED                 |

**Result: PARTIAL**

The executed procedures establish extraction capability and basic artifact consistency, but not complete electrical correctness of the extracted circuit.

## 14. Deferred Validation

### 14.1 Post-Layout Transient Simulation

The reference Makefile references an `inverter_top_tb_tran` testbench.

The corresponding schematic was not found at the expected location:

```text
macros/inverter/schematic/xschem/inverter_top_tb_tran.sch
```

Further investigation of the reference testbench organization is required.

The extracted netlists have not yet been validated through a complete post-layout transient simulation.

**Result: DEFERRED**

### 14.2 Interactive GUI Access

GTKWave and Xschem encountered display-server connectivity issues.

GTKWave version information was successfully retrieved using:

```bash
xvfb-run -a gtkwave -V
```

This establishes that the executable can initialize using a virtual display.

Interactive graphical editing and waveform inspection inside the container remain unverified.

**Result: PARTIAL**

### 14.3 Mixed-Signal Integration

The complete analog and digital mixed-signal integration workflow has not yet been executed.

Outstanding procedures include:

- Digital netlist conversion for mixed-signal simulation.
- Analog and digital interface validation.
- Top-level schematic integration.
- Mixed-signal functional simulation.
- Full-chip physical implementation.
- Top-level physical verification.

**Result: NOT TESTED**

### 14.4 Additional Verification Procedures

The following procedures remain outstanding:

- Host-native Cocotb simulator integration.
- Formal RTL-to-netlist equivalence.
- SDF-annotated gate-level timing simulation.
- Independent parasitic extraction comparison.
- Complete timing-path coverage analysis.
- Analog PVT characterization.
- Statistical mismatch characterization.
- CACE functional characterization regression.
- Full-chip manufacturing verification.

These procedures will be addressed as required during project-specific development.

## 15. Validation Summary

| Validation ID | Procedure                               | Status      |
| ------------- | --------------------------------------- | ----------- |
| VAL-001       | Host Python dependency consistency      | PASS        |
| VAL-002       | Container identity and permissions      | PASS        |
| VAL-003       | Shared workspace accessibility          | PASS        |
| VAL-004       | EDA executable availability             | PASS        |
| VAL-005       | PDK configuration and file availability | PASS        |
| VAL-006       | RTL linting                             | PASS        |
| VAL-007       | Verilog functional simulation           | PASS        |
| VAL-008       | Cocotb RTL regression                   | PASS        |
| VAL-009       | Digital synthesis                       | PASS        |
| VAL-010       | Digital physical implementation         | PASS        |
| VAL-011       | Configured multi-corner STA             | PASS        |
| VAL-012       | Digital Magic DRC                       | PASS        |
| VAL-013       | Digital LVS                             | PASS        |
| VAL-014       | Layout XOR                              | PASS        |
| VAL-015       | Gate-level functional simulation        | PASS        |
| VAL-016       | Analog schematic DC simulation          | PASS        |
| VAL-017       | Analog KLayout DRC                      | PASS        |
| VAL-018       | Analog KLayout LVS                      | PASS        |
| VAL-019       | Analog Magic DRC                        | DISCREPANCY |
| VAL-020       | Analog Magic and Netgen LVS             | PASS        |
| VAL-021       | KPEX artifact generation                | PASS        |
| VAL-022       | Direct Magic PEX artifact generation    | PASS        |
| VAL-023       | Extracted netlist comparison            | PARTIAL     |
| VAL-024       | Post-layout transient simulation        | DEFERRED    |
| VAL-025       | Interactive graphical tools             | PARTIAL     |
| VAL-026       | Mixed-signal integration                | NOT TESTED  |
| VAL-027       | Full-chip physical implementation       | NOT TESTED  |

## 16. Evidence Retention

Future project-specific validation runs should retain:

- Toolchain and PDK revision identifiers.
- Design Git commit identifiers.
- Simulation and implementation configuration files.
- Testbench source files.
- Random seeds where applicable.
- Regression summaries.
- Relevant timing and physical verification reports.
- Selected characterization datasets.
- Representative figures and layout renders.
- Known limitations and unexpected results.

Large intermediate artifacts should remain outside Git unless explicitly required for reproducibility or release.

The reference-design results in this document are recorded from the initial validation session. Original execution logs and generated artifacts are retained separately where available.

## 17. Environment Acceptance

The initial environment is accepted as suitable for beginning OpenTDC behavioural modelling, RTL development, analog circuit design, and incremental verification.

The principal digital implementation workflow has been exercised successfully.

Analog schematic simulation, configured LVS, and parasitic extraction have also been exercised successfully.

The unresolved analog DRC discrepancy, incomplete post-layout simulation, interactive GUI limitations, and outstanding mixed-signal integration tests remain open engineering items.

This acceptance establishes development readiness only.

It does not establish fabrication readiness, manufacturing signoff, or achievement of OpenTDC performance targets.
