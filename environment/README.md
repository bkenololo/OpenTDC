# OpenTDC Development Environment

This directory documents the development environment used for the OpenTDC mixed-signal ASIC project

The environment is designed to provide a consistent and reproducible toolchain across team members, covering behavioural modelling, circuit simulation, RTL verification, physical implementation, and layout verification.

## Environment Architecture

The development workflow is divided into two environments:

### Host Environment

The host environment is primarily used for:

- Git version control and repository management
- Python-based mathematical and behavioural modelling
- Source code development
- Data analysis and visualization
- Technical documentation

Python dependencies are managed using `uv` and an isolated virtual environment.

### Container Environment

ASIC design and implementation tools are provided through the IIC-OSIC-TOOLS Docker image.

The container environment is primarily used for:

- RTL simulation and verification
- Logic synthesis
- Digital physical implementation
- Static timing analysis
- Analog schematic design and circuit simulation
- Custom layout development
- Design rule checking (DRC)
- Layout versus schematic verification (LVS)
- Parasitic extraction (PEX)
- Mixed-signal integration

The project repository is shared between the host and container through a bind-mounted workspace. Both environments operate on the same project files.

GitHub authentication and repository management are performed on the host.

## Environment Configuration

| Component              | Baseline          |
| ---------------------- | ----------------- |
| Host operating system  | Linux recommended |
| Container engine       | Docker            |
| ASIC toolchain         | IIC-OSIC-TOOLS    |
| Container image tag    | 2026.12           |
| Process design kit     | IHP SG13G2        |
| Standard-cell library  | sg13g2_stdcell    |
| Host Python            | 3.12              |
| Python package manager | uv                |
| Version control        | Git and GitHub    |

Exact tool versions, image identifiers, and PDK revisions are documented in [VERSIONS.md](VERSIONS.md).

## Documentation

| Document                                       | Description                                                           |
| ---------------------------------------------- | --------------------------------------------------------------------- |
| [VERSIONS.md](VERSIONS.md)                     | Toolchain versions, container image, PDK revision, and dependencies   |
| [INSTALLATION.md](INSTALLATION.md)             | Installation and workspace configuration procedures                   |
| [VALIDATION.md](VALIDATION.md)                 | Environment verification procedures and reference-design test results |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md)       | Known issues, compatibility limitations, and verified workarounds     |
| [requirements-lock.txt](requirements-lock.txt) | Pinned host Python dependencies                                       |

## Getting Started

New contributors should follow the documentation in the following order:

1. Review the baseline configuration in `VERSIONS.md`.
2. Install and configure the required tools using `INSTALLATION.md`.
3. Execute the relevant environment checks in `VALIDATION.md`.
4. Consult `TROUBLESHOOTING.md` if compatibility issues occur.

## Reproducibility Policy

- Use the documented container image and PDK revision.
- Maintain isolated Python environments.
- Do not modify installed PDK files to resolve project-specific compatibility issues.
- Document changes to tool versions and configuration.
- Keep machine-specific paths and credentials outside version control.
- Do not commit installed tools, Python environments, or temporary simulation outputs.
- Validate environment changes before adopting them as a shared team baseline.

## Validation Scope

The initial environment has been tested using the IHP SG13G2 analog and mixed-signal chip reference template.

Digital RTL simulation, synthesis, physical implementation, static timing analysis, gate-level simulation, analog schematic simulation, LVS, and parasitic extraction have been exercised successfully.

Successful reference-design execution does not constitute manufacturing signoff for OpenTDC.
