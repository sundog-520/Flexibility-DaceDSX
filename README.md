# Flexibility co-simulation study

Simulation-based extension of flexibility concept for aggregated distributed energy systems

This research snapshot contains the standalone five-resource model, DaceDSX integration sources and archived evaluation CSVs. It uses the supplied project archive with the November 25 STEP06 validation patch. The patch restores the smoke scenario and updates the API test expectation. The simulation algorithms are unchanged.

## Quick check

From the repository root, with Python 3.12 and no third-party packages:

    python3 scripts/configure_local.py
    python3 verify.py

Use a fresh checkout. The first command generates two machine-specific property files from templates for later integration work. The second runs the existing zero-argument test functions directly with assertions enabled, validates the smoke scenario structure and runs the standalone example. It writes results_all_der/*.csv and checks device limits, clipping and aggregate consistency. The standalone requests differ from the grid scenarios.

The last checks recompute selected indicators from the supplied hourly records under DaceDSX-main/_data/results. They compare mean and maximum grid import (Table 4.1), target and delivery errors (4.2), and communication bound errors, delivery errors and target MAE (4.3) to the report at its displayed precision. Units are kW. Archived CSV checks cannot establish fresh AC power-flow execution.

## GitHub Actions

The workflow requests Ubuntu with Python 3.11 and 3.12 on push, pull request or manual dispatch. Inspect both job logs and download the standalone CSV artifacts. Record the commit SHA, run URL and environment with the result. A local check has run on Python 3.12 only. Remote jobs remain unverified.

## Live integration follow-up

Use a separate working copy to protect the reference CSVs. Set PROJECT_ROOT to the absolute checkout directory and see DaceDSX-main/README_Flexibility_Project.md for historical scenario instructions. Those instructions describe the original workstation and may reference omitted artifacts. This trimmed distribution excludes compiled JARs, unrelated examples, runtime logs, caches and the old archive. Preserve upstream license notices. DaceDSX upstream: https://github.com/cs7org/DaceDSX

Full integration still requires a compatible Kafka and Schema Registry deployment, Java/Maven build of SimService and the scenario sender, and Python wrapper dependencies including pandapower. Confirm local paths and executable permissions before launching. Start with the STEP08 peak-shaving scenario. Check six synchronized steps, controller messages, converged AC power flows and newly generated grid imports against the reference. Repeat with the remaining scenarios before claiming full reproduction. The supplied CI does not launch these services or test generalization to other networks.
