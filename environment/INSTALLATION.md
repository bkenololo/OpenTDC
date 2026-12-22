# OpenTDC Environment Installation Guide

This document describes the installation and configuration of the OpenTDC development environment for behavioural modelling, digital design, analog design, physical implementation, and mixed-signal verification.

The installation procedure is based on the reference environment documented in [VERSIONS.md](VERSIONS.md).

## 1. System Requirements

### 1.1 Recommended Hardware

| Component           | Recommended Configuration         |
| ------------------- | --------------------------------- |
| Processor           | x86_64, 4 or more logical cores   |
| RAM                 | 16 GB or more                     |
| Available storage   | 100 GB or more                    |
| Swap                | Approximately 8 GB                |
| Internet connection | Required for initial installation |

These are practical recommendations rather than strict minimum requirements. Resource requirements depend on simulation complexity and physical implementation size.

### 1.2 Operating System

The reference environment was validated on Ubuntu 26.04.1 LTS using an Ubuntu 24.04.5 LTS-based Docker container.

Native Linux is recommended for consistency with the reference environment.

Windows users may consider WSL2 with Docker integration. macOS and ARM-based systems may require additional compatibility checks.

These alternative host configurations have not been validated by the project.

### 1.3 Required Host Software

- Git
- Docker Engine
- curl
- uv
- Text editor
- SSH client

Installing native copies of Yosys, OpenROAD, Xschem, ngspice, KLayout, Magic, or Netgen is not required. These tools are provided by the container.

## 2. Host Environment Preparation

All commands in this section are executed on the host machine, not inside Docker.

### 2.1 Install Basic Utilities

For Ubuntu-based distributions:

```bash
sudo apt update

sudo apt install -y \
    git \
    curl \
    ca-certificates \
    openssh-client \
    build-essential \
    make
```

Install a preferred text editor if one is not already available.

### 2.2 Install Docker

Follow the official Docker Engine installation instructions for the host operating system:

https://docs.docker.com/engine/install/ubuntu/

Verify the installation:

```bash
docker --version
docker info
docker run --rm hello-world
```

The Docker daemon must be running and accessible to the current user.

If Docker requires elevated privileges, consult the official Linux post-installation instructions:

https://docs.docker.com/engine/install/linux-postinstall/

Membership in the Docker group grants root-equivalent privileges. Only configure this access on trusted machines and accounts.

### 2.3 Install uv

If uv is not already installed, follow:

https://docs.astral.sh/uv/getting-started/installation/

Verify:

```bash
uv --version
```

The reference uv version is recorded in `VERSIONS.md`.

### 2.4 Check Available Resources

```bash
free -h
swapon --show
df -h "$HOME"
nproc
uname -m
```

Ensure sufficient memory and storage are available before downloading the container image.

The reference machine uses 8 GiB of swap. Existing swap configurations should be inspected before making any changes.

## 3. GitHub Configuration

### 3.1 Configure Git Identity

```bash
git config --global user.name "Your Name"
git config --global user.email "Your GitHub Email"
```

Verify:

```bash
git config --global user.name
git config --global user.email
```

### 3.2 Configure SSH Authentication

Check whether an SSH key already exists:

```bash
ls -la ~/.ssh
```

If an appropriate SSH key already exists, reuse it.

Otherwise, generate a new key:

```bash
ssh-keygen -t ed25519 -C "Your GitHub Email"
```

Do not overwrite existing keys unintentionally.

Display the public key:

```bash
cat ~/.ssh/id_ed25519.pub
```

Add the public key to the GitHub account under:

Settings > SSH and GPG keys > New SSH key

Never upload or share the private key.

Verify authentication:

```bash
ssh -T git@github.com
```

Successful authentication produces a message identifying the GitHub account and explaining that GitHub does not provide shell access.

### 3.3 Repository Access

Contributors must be granted access to the private OpenTDC repository by a repository administrator.

Verify repository access:

```bash
git ls-remote git@github.com:bkenololo/OpenTDC.git
```

Successful SSH authentication alone does not establish repository-specific access or write permission.

## 4. Workspace Initialization

### 4.1 Create the Project Workspace

The following directory structure is recommended:

```bash
mkdir -p ~/Projects/OpenTDC

cd ~/Projects/OpenTDC

mkdir -p environment reference tools workspace
```

The resulting workspace structure is:

```text
~/Projects/OpenTDC/
├── environment/
├── reference/
├── tools/
├── workspace/
└── .venv/
```

The `.venv` directory will be created during Python environment installation.

The outer project directory is not the Git repository.

### 4.2 Clone OpenTDC

```bash
cd ~/Projects/OpenTDC/workspace

git clone git@github.com:bkenololo/OpenTDC.git

cd OpenTDC

git remote -v
git status
```

The shared project repository is located at:

```text
~/Projects/OpenTDC/workspace/OpenTDC
```

The outer project directory contains local dependencies and reference materials that are not part of the shared repository.

## 5. Python Environment

Python-based behavioural modelling and data analysis are performed on the host using an isolated virtual environment.

### 5.1 Install the Reference Python Version

```bash
cd ~/Projects/OpenTDC

uv python install 3.12.16
```

### 5.2 Create the Virtual Environment

```bash
uv venv --python 3.12.16 .venv
```

Activate the environment:

```bash
source .venv/bin/activate
```

Verify:

```bash
python --version
which python
```

The expected Python version is 3.12.16.

### 5.3 Install Project Dependencies

Once the project dependency lock file is available, install the pinned dependencies:

```bash
uv pip sync \
    workspace/OpenTDC/environment/requirements-lock.txt
```

This command must be executed with the dedicated OpenTDC virtual environment active.

Do not synchronize dependencies into the system Python environment.

### 5.4 Verify Python Dependencies

```bash
uv pip check
```

Verify package imports and versions:

```bash
python - <<'PY'
from importlib.metadata import version

packages = [
    "numpy",
    "scipy",
    "matplotlib",
    "pandas",
    "sympy",
    "cocotb",
    "pytest",
    "pytest-cov",
]

for package in packages:
    print(f"{package}: {version(package)}")
PY
```

Compare the reported versions against `VERSIONS.md`.

### 5.5 Daily Python Environment Usage

Activate the environment before running behavioural models:

```bash
source ~/Projects/OpenTDC/.venv/bin/activate
```

Deactivate when finished:

```bash
deactivate
```

## 6. IIC-OSIC-TOOLS Installation

### 6.1 Clone the Launcher Repository

```bash
cd ~/Projects/OpenTDC/tools

git clone https://github.com/iic-jku/IIC-OSIC-TOOLS.git

cd IIC-OSIC-TOOLS
```

Select the validated launcher revision:

```bash
git checkout --detach \
    50f397eb4819278ac4127fbc5d689ad659401dbd
```

Verify:

```bash
git rev-parse HEAD
```

Expected revision:

```text
50f397eb4819278ac4127fbc5d689ad659401dbd
```

The launcher repository is maintained separately from OpenTDC.

### 6.2 Download the Pinned Container Image

Download the exact reference image using its digest:

```bash
docker pull \
    hpretl/iic-osic-tools@sha256:2a21dd4f866df8b10a2ec1754348306339087e0315be6b7915a699a2aa869c19
```

Assign the expected launcher tag:

```bash
docker tag \
    hpretl/iic-osic-tools@sha256:2a21dd4f866df8b10a2ec1754348306339087e0315be6b7915a699a2aa869c19 \
    hpretl/iic-osic-tools:2026.12
```

Verify the image digest:

```bash
docker image inspect \
    hpretl/iic-osic-tools:2026.12 \
    --format '{{json .RepoDigests}}'
```

Compare the reported digest against `VERSIONS.md`.

Do not substitute a newer image tag without validating the resulting environment.

## 7. Container Configuration

### 7.1 Configure the Workspace Mount

Execute the following commands on the host:

```bash
cd ~/Projects/OpenTDC/tools/IIC-OSIC-TOOLS

export DESIGNS="$HOME/Projects/OpenTDC/workspace"

export DOCKER_TAG="2026.12"

export CONTAINER_USER="$(id -u)"

export CONTAINER_GROUP="$(id -g)"
```

The `DESIGNS` variable specifies the host workspace that will be mounted inside the container.

The user and group variables ensure that files generated inside the container use the host user's numeric UID and GID.

### 7.2 Launch the Container

```bash
./start_shell.sh
```

The container launcher may request additional confirmation depending on the local Docker configuration.

### 7.3 Verify Container Identity

The following commands are executed inside the container:

```bash
whoami
id
pwd
```

The numeric UID and GID should match those of the host user.

For the reference machine, both values are 1000. Other machines may use different values.

### 7.4 Verify the Shared Workspace

Inside the container:

```bash
cd /foss/designs

ls -la

cd OpenTDC

git status

test -w . && echo "Workspace is writable"
```

The OpenTDC repository must be visible and writable inside the container.

The host and container paths refer to the same project files:

| Environment | Repository Path                        |
| ----------- | -------------------------------------- |
| Host        | `~/Projects/OpenTDC/workspace/OpenTDC` |
| Container   | `/foss/designs/OpenTDC`                |

Changes made through either environment are reflected in the shared workspace.

GitHub authentication and Git push operations should be performed on the host.

## 8. PDK Configuration

### 8.1 Verify the Installed PDK

Inside the container:

```bash
ls -ld /foss/pdks/ihp-sg13g2

printenv PDK
printenv PDK_ROOT
printenv PDKPATH
printenv STD_CELL_LIBRARY
```

Expected configuration:

```text
PDK=ihp-sg13g2
PDK_ROOT=/foss/pdks
PDKPATH=/foss/pdks/ihp-sg13g2
STD_CELL_LIBRARY=sg13g2_stdcell
```

If these variables are missing or refer to another technology, inspect the container's PDK initialization configuration before proceeding.

Do not install another PDK version over the existing container PDK.

### 8.2 Verify PDK Directory Structure

```bash
ls "$PDKPATH"

ls "$PDKPATH/libs.ref/sg13g2_stdcell"

ls "$PDKPATH/libs.tech"
```

Verify the presence of standard-cell libraries, technology files, and analog simulation models.

### 8.3 Verify Standard-Cell Timing Libraries

```bash
find "$PDKPATH/libs.ref/sg13g2_stdcell" \
    -type f \
    -name "*.lib*"
```

The reference environment provides compressed Liberty timing libraries for six nominal process, voltage, and temperature combinations.

These libraries must remain in their original PDK installation.

Compatibility adjustments should be made in project configuration files rather than by modifying PDK files.

The PDK revision must match the baseline documented in `VERSIONS.md`.

## 9. Tool Availability Checks

### 9.1 Digital and Analog Tools

Inside the container:

```bash
for tool in \
    yosys \
    openroad \
    sta \
    librelane \
    verilator \
    iverilog \
    gtkwave \
    xschem \
    ngspice \
    klayout \
    magic \
    netgen \
    cace \
    kpex \
    python3
do
    if command -v "$tool" >/dev/null 2>&1; then
        printf "[FOUND]   %s\n" "$tool"
    else
        printf "[MISSING] %s\n" "$tool"
    fi
done
```

All listed tools should be available.

### 9.2 Physical Verification Utilities

```bash
for tool in sak-drc.sh sak-lvs.sh sak-pex.sh
do
    if command -v "$tool" >/dev/null 2>&1; then
        printf "[FOUND]   %s\n" "$tool"
    else
        printf "[MISSING] %s\n" "$tool"
    fi
done
```

### 9.3 Version Verification

Follow the version verification commands in `VERSIONS.md`.

Tool availability and version checks establish that the executables are present. Functional correctness must be evaluated separately.

## 10. Reference Design Installation

The reference design is used to validate the toolchain independently of the OpenTDC implementation.

### 10.1 Clone the Reference Design

Execute on the host:

```bash
cd ~/Projects/OpenTDC/workspace

git clone \
    https://github.com/iic-jku/ihp-sg13g2-ams-chip-template.git

cd ihp-sg13g2-ams-chip-template
```

Select the validated upstream revision:

```bash
git checkout --detach \
    789d094e184f52d6728344f447fc4fc481df35e9
```

Initialize submodules:

```bash
git submodule update --init --recursive
```

Verify:

```bash
git rev-parse HEAD
git submodule status
```

### 10.2 Verify Container Access

Inside the container:

```bash
cd /foss/designs/ihp-sg13g2-ams-chip-template

ls -la

ls macros/
```

The counter and inverter reference macros should be available.

### 10.3 Reference Design Compatibility

The pinned reference design requires local compatibility adjustments for the installed LibreLane and PDK versions.

Follow the documented configuration adjustments in `TROUBLESHOOTING.md` before running the physical implementation flow.

Do not modify the installed PDK.

Do not execute the complete reference-design build without reviewing the validation procedure.

## 11. Daily Development Workflow

### 11.1 Start an Existing Container

On the host, identify the existing container:

```bash
docker ps -a \
    --format '{{.Names}}\t{{.Status}}'
```

For the reference machine, the container name is:

```text
iic-osic-tools_shell_uid_1000
```

Start and attach to the stopped container:

```bash
docker start -ai iic-osic-tools_shell_uid_1000
```

Replace the container name if the local installation uses a different name.

If the container is already running, open an additional shell using:

```bash
docker exec -it iic-osic-tools_shell_uid_1000 bash
```

Verify the user identity and workspace mount after attaching.

### 11.2 Host Development Terminal

```bash
cd ~/Projects/OpenTDC/workspace/OpenTDC

source ~/Projects/OpenTDC/.venv/bin/activate
```

Use this terminal for:

- Git operations
- Python behavioural modelling
- Data analysis
- Documentation
- Source code editing

### 11.3 Container Development Terminal

```bash
cd /foss/designs/OpenTDC
```

Use this terminal for:

- RTL simulation
- Synthesis
- Physical implementation
- Circuit simulation
- Layout verification
- Parasitic extraction

A split-terminal configuration is recommended for convenient access to both environments.

### 11.4 Container Recreation

If the container must be recreated, repeat the environment variable configuration in Section 7 before launching it.

Do not assume that exported shell variables persist across terminal sessions.

Before removing an existing container, inspect its mounts and confirm that important files are stored in the shared host workspace.

## 12. Graphical Tool Access

Some EDA tools require a graphical display.

The reference environment currently supports batch-mode execution, but interactive GUI connectivity has not been fully validated.

GTKWave version information can be obtained using a temporary virtual X server:

```bash
xvfb-run -a gtkwave -V
```

This does not provide an interactive waveform viewer.

Graphical access should be configured according to the host display server and container launcher documentation.

Do not disable display-server access controls globally as a workaround.

## 13. Next Steps

After completing installation, follow [VALIDATION.md](VALIDATION.md) to verify the functionality of the development environment.

Consult [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for known compatibility issues and verified workarounds.

Installation completion alone does not establish manufacturing readiness or complete mixed-signal verification.

All environment deviations and unresolved validation issues should be documented before generating results intended for comparison with the project baseline.
