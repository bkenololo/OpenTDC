# Environment Troubleshooting and Known Issues

## 1. Purpose

This document records compatibility issues, configuration problems, diagnostic procedures, and verified workarounds encountered during the establishment of the OpenTDC development environment.

The issues documented here apply to the reference toolchain configuration described in [VERSIONS.md](VERSIONS.md).

Functional validation results are documented in [VALIDATION.md](VALIDATION.md).

**Baseline date:** 22 December 2026

## 2. Troubleshooting Principles

The following principles apply when investigating environment-related problems:

- Identify the failing tool and execution stage before modifying configuration.
- Inspect error messages and original execution logs.
- Verify the actual executable version.
- Verify the selected PDK and standard-cell library.
- Distinguish environment compatibility problems from design defects.
- Prefer minimal and reversible configuration changes.
- Do not modify installed PDK files to suppress errors.
- Do not disable verification checks solely to obtain a passing result.
- Record unresolved discrepancies explicitly.
- Rerun the affected validation procedure after applying a workaround.

## 3. Issue Register

| Issue ID | Description                                  | Status                 |
| -------- | -------------------------------------------- | ---------------------- |
| ENV-001  | Compressed Liberty library incompatibility   | Resolved               |
| ENV-002  | Deprecated LibreLane configuration keys      | Resolved               |
| ENV-003  | Container GUI connectivity                   | Workaround available   |
| ENV-004  | Unsafe Magic flattening wildcard             | Workaround verified    |
| ENV-005  | Magic and KLayout NBL.d discrepancy          | Unresolved             |
| ENV-006  | Netgen mm_ok property comparison             | Conditionally resolved |
| ENV-007  | Missing reference transient testbench        | Deferred               |
| ENV-008  | Container UID/GID mismatch                   | Resolved               |
| ENV-009  | Workspace configuration persistence          | Workaround verified    |
| ENV-010  | PDK metadata and runtime version differences | Documented             |

## 4. ENV-001 — Compressed Liberty Library Incompatibility

### Affected Components

- LibreLane 3.1.0.dev8
- IHP SG13G2 standard-cell timing libraries
- Reference counter macro

### Symptoms

The initial reference counter physical implementation failed during configuration validation.

The reference configuration specified Liberty files with the `.lib` extension, while the installed PDK distributed the corresponding files in compressed `.lib.gz` format.

### Diagnosis

Inside the container:

```bash
find "$PDKPATH/libs.ref/sg13g2_stdcell" \
    -type f \
    -name "*.lib*"
```

Inspect the reference configuration:

```bash
cd /foss/designs/ihp-sg13g2-ams-chip-template

grep -nE '\.lib|CELL_LIBS|^LIB:' \
    macros/counter/flow/librelane/config.yaml
```

Compare the configured library paths against the actual installed files.

### Resolution

Update the reference macro configuration to reference the installed `.lib.gz` files.

Do not decompress, rename, or otherwise modify the original PDK libraries.

The combined configuration adjustment for ENV-001 and ENV-002 is provided in Section 5.

### Verification

The reference counter physical implementation completed successfully after correcting the library references and deprecated configuration keys.

**Status: Resolved**

## 5. ENV-002 — Deprecated LibreLane Configuration Keys

### Affected Components

- LibreLane 3.1.0.dev8
- Reference counter macro configuration

### Symptoms

The reference configuration contained keys that were deprecated or incompatible with the installed LibreLane version.

### Configuration Mapping

| Original Key      | Updated Key      |
| ----------------- | ---------------- |
| LIB               | CELL_LIBS        |
| FP_PDN_MULTILAYER | PDN_MULTILAYER   |
| FP_PIN_ORDER_CFG  | IO_PIN_ORDER_CFG |

### Resolution

The following procedure applies specifically to the pinned reference counter configuration.

Inside the container:

```bash
cd /foss/designs/ihp-sg13g2-ams-chip-template
```

Inspect existing configuration changes before proceeding:

```bash
git status --short

git diff -- macros/counter/flow/librelane/config.yaml
```

If the original configuration has not already been corrected, apply the combined ENV-001 and ENV-002 adjustment:

```bash
sed -i \
    -e 's/\.lib$/\.lib.gz/' \
    -e 's/^LIB:/CELL_LIBS:/' \
    -e 's/^FP_PDN_MULTILAYER:/PDN_MULTILAYER:/' \
    -e 's/^FP_PIN_ORDER_CFG:/IO_PIN_ORDER_CFG:/' \
    macros/counter/flow/librelane/config.yaml
```

This command modifies the reference configuration file.

Review the resulting changes:

```bash
git diff -- macros/counter/flow/librelane/config.yaml
```

The expected changes are limited to the Liberty file extensions and the three configuration key replacements.

### Verification

```bash
time make -C macros/counter librelane-magicdrc
```

The corrected reference configuration completed synthesis, physical implementation, static timing analysis, and the configured physical verification procedures.

Detailed results are recorded in `VALIDATION.md`.

### Scope

The adjustment has been validated for the reference counter macro only.

Other macros and top-level configurations may require similar changes, but their configuration files must be inspected individually.

Do not apply these substitutions recursively to the entire reference repository or PDK.

**Status: Resolved**

## 6. ENV-003 — Container GUI Connectivity

### Affected Components

- GTKWave
- Xschem
- Host-to-container graphical display connection

### Symptoms

GTKWave reported:

```text
Could not initialize GTK! Is DISPLAY env var/xhost set?
```

Xschem reported that the X server connection could not be established and continued in text-only mode.

The container had the following display environment variable:

```text
DISPLAY=:0
```

A configured DISPLAY variable does not guarantee that the graphical server is accessible or that the container has the required authorization.

### Diagnosis

Inside the container:

```bash
printf 'DISPLAY=%s\n' "$DISPLAY"

command -v gtkwave
command -v xschem
command -v xvfb-run

ls -ld /tmp/.X11-unix
```

Inspect the host display session and container display configuration before changing access permissions.

On the host:

```bash
printf 'Session type: %s\n' "$XDG_SESSION_TYPE"

printf 'DISPLAY=%s\n' "$DISPLAY"

printf 'WAYLAND_DISPLAY=%s\n' "$WAYLAND_DISPLAY"
```

### Verified GTKWave Workaround

A temporary virtual X server can be used for version information:

```bash
xvfb-run -a gtkwave -V
```

Observed version:

```text
GTKWave Analyzer v4.0.0-prealpha (e40ba79)
```

### Verified Xschem Batch Operation

The reference DC simulation completed successfully despite the display warning:

```bash
cd /foss/designs/ihp-sg13g2-ams-chip-template

make -C macros/inverter sim-xschem \
    TB=inverter_tb_dc_vout
```

### Limitations

The virtual X server workaround does not provide an interactive graphical interface.

Batch-mode simulation and netlisting remain usable.

Interactive schematic editing, layout editing, and waveform inspection inside the container require further validation.

Do not globally disable X server access controls using unrestricted `xhost` permissions.

**Status: Workaround available; interactive GUI access unresolved**

## 7. ENV-004 — Unsafe Magic Flattening Wildcard

### Affected Components

- Magic
- sak-drc.sh
- Reference inverter macro Makefile

### Symptoms

The following command failed:

```bash
make -C macros/inverter magic-verify CELL=inverter_top
```

The reference Makefile supplied the following flattening argument to the verification wrapper:

```bash
-f "*"
```

The installed wrapper rejected the argument because it matched the top-level layout cell.

Flattening away the top-level cell could result in an invalid or empty verification target.

### Diagnosis

Inspect the reference Makefile:

```bash
cd /foss/designs/ihp-sg13g2-ams-chip-template/macros/inverter

grep -nE 'sak-drc|magic-drc|magic-verify' Makefile
```

Identify the installed verification wrapper:

```bash
command -v sak-drc.sh
```

Inspect the layout hierarchy using KLayout's Python interface:

```bash
python3 - <<'PY'
import klayout.db as kdb

layout = kdb.Layout()
layout.read("layout/inverter_top.gds")

print("Top cells:")
for cell in layout.top_cells():
    print(cell.name)

print("\nAll cells:")
for cell in layout.each_cell():
    print(cell.name)
PY
```

The reference layout contains one top-level cell named `inverter_top` and subordinate inverter, transistor, and via-related cells.

### Verified Workaround

Replace the unrestricted wildcard with explicit subordinate cell patterns when invoking the wrapper:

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

These patterns avoid matching the reference top-level cell.

### Verification Result

The Magic DRC procedure executed successfully as a checking operation.

However, it reported four NBL.d markers.

These markers constitute a separate verification discrepancy documented under ENV-005.

The workaround resolves the unsafe flattening configuration but does not establish a clean DRC result.

### Scope

The explicit patterns are specific to the reference inverter layout hierarchy.

Future OpenTDC layouts must be inspected before defining their flattening patterns.

The original reference Makefile was not modified during this investigation.

**Status: Workaround verified**

## 8. ENV-005 — Magic and KLayout NBL.d Discrepancy

### Affected Components

- IHP SG13G2 physical verification rule decks
- Magic DRC
- KLayout DRC
- Reference inverter_top layout

### Observed Results

| Verification Engine | Result          |
| ------------------- | --------------- |
| KLayout DRC         | 0 violations    |
| Magic DRC           | 4 NBL.d markers |

Both verification procedures operated on the same reference GDS layout.

The Magic report identified the following rule:

```text
Deep N-well spacing to N-well < 2.2um (NBL.d)
```

### Reported Marker Coordinates

Coordinates are expressed in micrometres.

| Marker | Lower-Left Coordinate | Upper-Right Coordinate |
| ------ | --------------------- | ---------------------- |
| 1      | (41.580, 55.190)      | (43.780, 57.390)       |
| 2      | (10.400, 55.090)      | (12.600, 57.290)       |
| 3      | (41.580, 24.630)      | (43.780, 26.830)       |
| 4      | (10.400, 24.530)      | (12.600, 26.730)       |

The marker count does not necessarily correspond to four independent layout defects.

### Diagnostic Procedure

The following commands were executed from the inverter macro directory.

#### Hierarchical Checking

```bash
sak-drc.sh -d -m \
    -w verification/drc/diagnostic_hierarchical \
    layout/inverter_top.gds
```

#### PDK-Defined Flattening

```bash
sak-drc.sh -d -m -p \
    -w verification/drc/diagnostic_pdk \
    layout/inverter_top.gds
```

#### Via-Only Flattening

```bash
sak-drc.sh -d -m \
    -f "Via" \
    -f "via_stack*" \
    -w verification/drc/diagnostic_vias \
    layout/inverter_top.gds
```

All three diagnostic configurations reported the same four NBL.d markers at the same locations.

The discrepancy was not eliminated by changing the tested flattening configurations.

### Rule Implementation Investigation

The Magic rule definition was inspected in:

```text
$PDKPATH/libs.tech/magic/ihp-sg13g2-drc.tech
```

The relevant Magic spacing rule uses:

```text
spacing dnwell allnwell 2200 surround_ok
```

The KLayout NBL.d implementation was inspected in the PDK's `5_3_nbulay.drc` rule deck.

The KLayout implementation includes connectivity-aware separation operations and additional P-well-related geometric filtering.

Both implementations reference a nominal spacing requirement of 2.2 µm, but their geometric and connectivity operations differ.

The KLayout execution log confirmed that the NBL.d rule was executed.

### Current Interpretation

Differences in the rule implementations provide a possible explanation for the inconsistent verification results.

However, the exact cause of the discrepancy has not been conclusively established.

The Magic markers must not be classified as false positives without further investigation.

### Interim Engineering Policy

During initial OpenTDC development:

- Use KLayout as the primary analog DRC and LVS workflow.
- Retain Magic and Netgen as supplementary verification tools.
- Investigate discrepancies between verification engines.
- Do not waive unexplained violations.
- Do not modify installed rule decks to obtain clean reports.
- Consult the applicable foundry verification requirements before manufacturing signoff.

This interim policy is a development workflow decision, not a determination that one verification engine is universally authoritative.

### Required Follow-Up

- Inspect the physical geometry at the reported marker locations.
- Confirm the intended well connectivity.
- Investigate the applicable NBL.d rule interpretation.
- Compare derived layers between verification engines.
- Review relevant upstream PDK issues and revisions.
- Establish an appropriate verification strategy before fabrication.

**Status: Unresolved**

## 9. ENV-006 — Netgen mm_ok Property Comparison

### Affected Components

- Magic extraction
- Netgen LVS
- IHP SG13G2 transistor properties

### Symptoms

An existing reference LVS report contained device property comparison errors associated with `mm_ok`.

The report indicated matching circuit topology but discrepancies involving the device property.

The report predated the current validation run and was therefore not accepted as current evidence.

### Resolution

Execute a fresh LVS procedure from the inverter macro directory:

```bash
time make magic-lvs CELL=inverter_top
```

The installed verification wrapper generated a Netgen setup configuration that automatically excluded the `mm_ok` property from comparison.

The exclusion was part of the installed wrapper's configured behaviour.

No manual property suppression was introduced.

### Verification Result

The fresh LVS report indicated that the circuits matched uniquely.

All ten external ports matched.

Parallel device reduction produced equivalent transistor counts between the schematic and extracted layout.

### Limitations

The configured LVS result establishes equivalence under the active comparison rules.

It does not independently establish equivalence of the excluded `mm_ok` property.

Future mismatch-sensitive circuit characterization should separately verify the intended device model and property configuration.

**Status: Conditionally resolved for configured LVS**

## 10. ENV-007 — Missing Reference Transient Testbench

### Affected Components

- Reference inverter macro
- Xschem
- Post-layout transient simulation

### Symptoms

The reference Makefile references a testbench named:

```text
inverter_top_tb_tran
```

The corresponding schematic was not found at the expected location:

```text
schematic/xschem/inverter_top_tb_tran.sch
```

### Diagnosis

From the inverter macro directory:

```bash
find schematic -type f -name '*tran*'

git ls-files | grep -E 'tb_tran|inverter_top'

grep -nE 'sim-xschem|sim-all|inverter_top_tb_tran' Makefile
```

Inspect the existing testbenches and extracted subcircuit symbols:

```bash
ls schematic/xschem/

head -n 60 schematic/xschem/inverter_top_pex.sym
```

These commands are intended to identify the available simulation sources and their organization.

### Current State

The schematic DC simulation completed successfully.

Full-RC extracted netlists were generated using the KPEX workflow and direct Magic extraction.

Both extracted netlists have consistent external port ordering and element counts.

However, a complete post-layout transient simulation has not been executed.

### Required Follow-Up

- Locate the intended reference transient testbench.
- Inspect the existing single-inverter transient testbench.
- Confirm the extracted subcircuit interface.
- Establish a valid extracted-netlist simulation procedure.
- Compare schematic and post-layout transient behaviour.

A project-specific testbench may be developed if the upstream reference testbench is unavailable.

**Status: Deferred**

## 11. ENV-008 — Container UID/GID Mismatch

### Affected Components

- Docker container launcher
- Shared workspace
- Host filesystem permissions

### Symptoms

The initial container executed using UID 0 and GID 0.

Files generated inside the bind-mounted workspace could consequently be owned by root on the host.

This creates potential permission problems during source editing, cleanup, and Git operations.

### Diagnosis

On the host:

```bash
id
```

Inside the container:

```bash
id

ls -ld /foss/designs
```

Compare the numeric UID and GID values between both environments.

### Verified Resolution

Before launching a new container, configure the following variables on the host:

```bash
cd ~/Projects/OpenTDC/tools/IIC-OSIC-TOOLS

export DESIGNS="$HOME/Projects/OpenTDC/workspace"

export DOCKER_TAG="2026.12"

export CONTAINER_USER="$(id -u)"

export CONTAINER_GROUP="$(id -g)"
```

Launch:

```bash
./start_shell.sh
```

If an existing container was created with incorrect settings, its configuration must be inspected before recreation.

Removing a container deletes its writable container layer. Important files outside bind mounts must be backed up before removal.

### Verification

Inside the corrected container:

```bash
id

cd /foss/designs/OpenTDC

test -w . && echo "Workspace is writable"
```

The reference environment successfully operated with UID 1000 and GID 1000.

The shared workspace remained accessible and writable.

Avoid recursive permission changes across the entire project or PDK as a substitute for correcting the container identity.

**Status: Resolved**

## 12. ENV-009 — Workspace Configuration Persistence

### Affected Components

- IIC-OSIC-TOOLS launcher
- Host shell environment variables
- Docker bind mounts

### Symptoms

After opening a new host terminal, the previously exported `DESIGNS` variable was no longer available.

The launcher selected its default design directory instead of the intended OpenTDC workspace.

The existing container retained its original mount configuration.

### Diagnosis

On the host:

```bash
printf 'DESIGNS=%s\n' "$DESIGNS"

docker ps -a \
    --format '{{.Names}}\t{{.Status}}'
```

Inspect the existing container mounts:

```bash
docker inspect iic-osic-tools_shell_uid_1000 \
    --format '{{range .Mounts}}{{println .Source "->" .Destination}}{{end}}'
```

Replace the container name when required.

### Verified Workaround

For an existing stopped container with the correct configuration:

```bash
docker start -ai iic-osic-tools_shell_uid_1000
```

This reuses the existing container and its configured bind mounts.

Before creating a replacement container, repeat the environment variable configuration documented in `INSTALLATION.md`.

### Verification

Inside the container:

```bash
cd /foss/designs/OpenTDC

pwd
ls -la
git status
```

The repository must correspond to the intended host workspace.

### Prevention

- Do not assume exported variables persist across terminal sessions.
- Inspect existing container mounts before recreation.
- Keep project source files inside the shared workspace.
- Avoid deleting a working container solely because the launcher selected a different default path.

**Status: Workaround verified**

## 13. ENV-010 — PDK Metadata and Runtime Version Differences

### Affected Components

- PDK version metadata
- IIC-OSIC-TOOLS runtime executables

### Observed Differences

| Tool    | PDK Metadata | Installed Runtime |
| ------- | ------------ | ----------------- |
| Xschem  | 3.4.8RC      | 3.4.8RC           |
| ngspice | 43           | 47                |
| KLayout | 0.30.5       | 0.30.14           |
| Magic   | 8.3.589      | 8.3.715           |

### Interpretation

The PDK metadata describes a tool configuration that differs from parts of the installed container environment.

This does not automatically establish an incompatibility.

The actual executable versions must be recorded when reporting experimental results.

### Engineering Policy

- Use the pinned container image as the reference toolchain.
- Record actual executable versions.
- Evaluate compatibility through functional validation.
- Do not downgrade tools solely to match PDK metadata.
- Investigate specific failures before changing tool versions.

**Status: Documented**

## 14. Common Diagnostic Procedures

### 14.1 Verify the Current Execution Environment

```bash
pwd
whoami
id
uname -m
```

Determine whether the command is being executed on the host or inside the container.

### 14.2 Verify Tool Availability

```bash
command -v yosys
command -v openroad
command -v librelane
command -v ngspice
command -v xschem
command -v klayout
command -v magic
command -v netgen
```

### 14.3 Verify PDK Selection

```bash
printenv PDK
printenv PDK_ROOT
printenv PDKPATH
printenv STD_CELL_LIBRARY
```

### 14.4 Verify Resource Availability

```bash
free -h
df -h .
nproc
```

On the host:

```bash
swapon --show
docker system df
```

Do not execute Docker cleanup commands without reviewing which containers, images, and volumes would be removed.

### 14.5 Verify Reference Configuration Changes

```bash
git status --short
git diff
git rev-parse HEAD
```

A reference repository with local compatibility adjustments must not be described as an unmodified upstream checkout.

### 14.6 Verify Report Freshness

Before interpreting a generated report, inspect its modification timestamp:

```bash
stat path/to/report
```

Replace the example path with the actual report location.

A failed command may leave reports from previous executions in the output directory.

An existing report must not be interpreted as evidence of a successful current execution without confirming that it belongs to the current run.

## 15. Reporting New Issues

New environment issues should include the following information:

```text
Issue ID:
Date:
Reported by:
Affected tool:
Tool version:
PDK revision:
Design Git revision:
Execution environment:
Working directory:
Command executed:
Expected behaviour:
Observed behaviour:
Error messages:
Diagnostic procedures:
Suspected cause:
Verified cause:
Workaround:
Verification result:
Remaining limitations:
Status:
```

Sensitive information, private credentials, and unnecessary machine-specific information must be removed before sharing diagnostic logs.

## 16. Outstanding Engineering Items

The following items remain open:

- Interactive graphical access inside the container.
- Resolution of the Magic and KLayout NBL.d discrepancy.
- Complete post-layout transient simulation.
- Full mixed-signal integration validation.
- Full-chip implementation and physical verification.
- Independent clean-machine reproduction of the environment.

These items do not prevent initial behavioural modelling or incremental digital and analog design development.

However, they must be addressed where applicable before claiming complete system verification or fabrication readiness.

## 17. Maintenance Policy

This document should be updated whenever a new environment issue is identified, a workaround is verified, or an existing issue is resolved.

Resolved issues should remain documented to preserve the engineering history and prevent repeated investigation.

Verification discrepancies must remain open until their resolution is supported by sufficient technical evidence.
