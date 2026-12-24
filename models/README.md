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

## Tools

- Python
- NumPy
- SciPy
- Matplotlib
- pytest