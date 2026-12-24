# OpenTDC Models

Mathematical and behavioural models for the OpenTDC project.

## Objectives

- Develop and validate mathematical models for individual TDC components.
- Evaluate architectural options through functional and performance analysis.
- Investigate timing errors, non-idealities, and calibration methods.
- Provide a reference model for analog and digital hardware development.

## Development Approach

The modelling process follows a bottom-up modular approach:

1. Mathematical formulation of individual components.
2. Functional model implementation.
3. Unit testing and validation.
4. Architecture comparison and performance analysis.

Architectural decisions are evaluated against the project specifications and available circuit characterization data.

## Modelling Scope

- Ring oscillator architecture
- Coarse counter
- Fine measurement
- Event capture
- Coarse-fine reconstruction
- Calibration
- System and control

## Directory Structure

- **Component folders** (`ring_oscillator/`, `coarse_counter/`, etc.): Contain the functional and mathematical models of individual TDC components.
- **`experiments/`**: Contains scripts for architecture comparison, parameter sweeps, performance analysis, and visualization.
- **`tests/`**: Contains unit tests to verify mathematical correctness and functional behaviour.
- **`results/`**: Stores automatically generated numerical summaries and figures from experiments.

## Tools

- Python
- NumPy
- SciPy
- Matplotlib
- pytest

## Usage Guide

### 1. Working Directory

Navigate to the OpenTDC repository root and ensure the Python virtual environment is activated.

```bash
cd <path-to-OpenTDC>
```

### 2. Unit Testing

Command template:

```bash
python -m pytest models/tests/unit/test_<module>.py -v
```

Example:

```bash
python -m pytest models/tests/unit/test_operating_mode.py -v
```

### 3. Running Experiments

Command template:

```bash
python -m models.experiments.<component>.sweep_<module>
```

Example:

```bash
python -m models.experiments.ring_oscillator.sweep_operating_mode
```

Numerical results and figures are automatically exported to:

```text
models/results/<component>/<architecture_id>_<module>/
```
