# Flexibility aggregation with DaceDSX

[![Portable tests](https://github.com/sundog-520/Flexibility-DaceDSX/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/sundog-520/Flexibility-DaceDSX/actions/workflows/verify.yml)
[![Live co-simulation](https://github.com/sundog-520/Flexibility-DaceDSX/actions/workflows/live.yml/badge.svg)](https://github.com/sundog-520/Flexibility-DaceDSX/actions/workflows/live.yml)

**Simulation-based extension of flexibility concept for aggregated distributed energy systems**

Runze Zhu · Projektarbeit · FAU Erlangen-Nürnberg

How closely can a fleet of five distributed energy resources track a 60 kW grid import target? In this six-step study, peak shaving reduced maximum grid import from **69.879 to 60.002 kW**. When the EV became unavailable for two steps, the peak reached **64.371 kW**. The difference shows why a controller needs to distinguish planned power from delivered power.

[Reproduce the study](docs/reproduction.md) · [Inspect the scenario files](DaceDSX-main/_data/scenarios/) · [Review proposed TA5 requirements](docs/TA5.md)

## How the simulation works

A stationary battery, an electric vehicle, a photovoltaic system, a household load and a heat pump each report a feasible power interval. Positive power denotes consumption or charging. Negative power denotes injection or discharge.

1. The [fleet model](all_der_fleet.py) sums the lower and upper limits separately.
2. The [controller](DaceDSX-main/ControllerWrapper/ControllerWrapper.py) sends a fleet request. For peak shaving it subtracts a baseline-derived background profile from 60 kW and clips the result to the communicated limits.
3. The [disaggregator](interval_disaggregation.py) clips the request to the current feasible range and assigns each device the same fraction of its interval width, starting at its own lower bound.
4. The [grid wrapper](DaceDSX-main/pandapowerWrapper/) applies the dispatch, solves the AC power flow and returns the applied device powers. The [flexibility wrapper](DaceDSX-main/FlexAbilityWrapper/) records the outcome and updates the fleet. DaceDSX synchronizes the two wrappers. The controller responds to Kafka messages.

## Results

![Six hourly steps. Peak shaving tracks 60 kW closely. Greedy control starts near 14 kW and ends near 60 kW.](docs/grid-import.png)

| Strategy | Mean import (kW) | Maximum import (kW) |
| --- | ---: | ---: |
| No flexibility control | 67.223 | 69.879 |
| Midpoint | 71.466 | 79.654 |
| Greedy minimum import | 49.049 | 60.057 |
| Peak shaving | 59.965 | 60.002 |

Greedy control achieved the lowest mean import. Peak shaving tracked the target most closely, with a mean absolute error of 0.035 kW. The target is a reference for the controller, not a guaranteed grid limit.

| Change to peak shaving | Mean absolute target error (kW) | Maximum absolute delivery error (kW) |
| --- | ---: | ---: |
| Normal operation | 0.035 | 0.000 |
| Battery power reduced by 50% at steps 2 and 3 | 0.872 | 2.560 |
| EV unavailable at steps 2 and 3 | 1.392 | 4.388 |
| One-step delay | 0.035 | 0.000 |
| Last value held at steps 2 and 3 | 0.035 | 0.000 |

The communication cases substitute stale bounds in software. The maximum lower-bound errors reached 24.732 and 22.341 kW respectively, yet requests remained feasible in these traces. This experiment does not measure Kafka reliability. The results cover one network, five devices and a fixed six-step reference profile. Other fleets and longer horizons require new tests.

[Strategy data](DaceDSX-main/_data/results/step08_all_strategies/per_step_comparison.csv) · [Execution disturbances](DaceDSX-main/_data/results/step09_uncertainty_comparison/uncertainty_per_step.csv) · [Communication cases](DaceDSX-main/_data/results/step10_communication_comparison/communication_per_step.csv)

## Run the checks

From the repository root in a clean checkout, use Python 3.11 or 3.12 with no extra packages.

```bash
python3 scripts/configure_local.py
python3 verify.py
```

This runs 65 tests, validates the adapter structure, runs the standalone example and checks selected report metrics against archived CSVs. For new power flows, follow the [live workflow instructions](docs/reproduction.md#live-run).

[GitHub Actions run 50132093456](https://github.com/sundog-520/Flexibility-DaceDSX/actions/runs/50132093456) rebuilt the Java components and ran one baseline and seven closed-loop scenarios. All 48 power flows converged. The [tested revision](https://github.com/sundog-520/Flexibility-DaceDSX/commit/fe3bfda1a1be3d2aa44f4df1a342b5c13d509b9e) identifies the code used for this result. Badges show current workflow status.

## Attribution

This project builds on [DaceDSX](https://github.com/cs7org/DaceDSX). See the [upstream license](DaceDSX-main/LICENSE) and notices in individual components. Some adapter names and configuration paths retain the original spelling `FlexAbility` for compatibility.
