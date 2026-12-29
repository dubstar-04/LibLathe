# LibLathe

[![PyPI](https://img.shields.io/pypi/v/liblathe)](https://pypi.org/project/liblathe/)
[![Python versions](https://img.shields.io/pypi/pyversions/liblathe)](https://pypi.org/project/liblathe/)
[![Build](https://github.com/dubstar-04/LibLathe/actions/workflows/python-package.yml/badge.svg?branch=main)](https://github.com/dubstar-04/LibLathe/actions)
[![Coverage](https://codecov.io/gh/dubstar-04/LibLathe/branch/main/graph/badge.svg)](https://codecov.io/gh/dubstar-04/LibLathe/)

LibLathe is an experimental Python library for generating CNC lathe toolpaths
and G-code, with a geometry core written in C++.

> **Experimental software:** Always validate generated toolpaths, machine setup,
> and postprocessed output. LibLathe does not verify machining safety or
> machine, tool-holder, and fixture clearance.

## Install

```bash
python -m pip install liblathe
```

To run the examples or use the plotting and debugging tools in `liblathe.debug`,
install the `dev` extra to include Pillow.

```bash
python -m pip install "liblathe[dev]"
```

## Documentation

Read the [LibLathe documentation](https://liblathe.readthedocs.io/en/latest/) for
usage, geometry, tooling, and operation details.

## Source

Find the source code and report issues on [GitHub](https://github.com/dubstar-04/LibLathe).
