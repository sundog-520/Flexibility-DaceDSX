# Reproducing the flexibility study

Use a fresh checkout. Keep the [archived results](../DaceDSX-main/_data/results/) unchanged so they remain available for comparison. The paths in this guide are relative to the repository root. The [live workflow](../.github/workflows/live.yml) defines the build and runtime environment.

## Portable check

```bash
git clone https://github.com/sundog-520/Flexibility-DaceDSX.git
cd Flexibility-DaceDSX
git rev-parse HEAD
python3 scripts/configure_local.py
python3 verify.py
```

Use Python 3.11 or 3.12 with assertions enabled. To reproduce the historical revision, run `git switch --detach fe3bfda1a1be3d2aa44f4df1a342b5c13d509b9e` before configuration. The configuration script generates local properties for SimService and pandapower. It stops if existing settings conflict. Use a separate checkout if you have local changes.

Expect 65 tests, a structure check, six fleet rows and 30 device setpoints in the standalone results. The standalone request profile differs from the grid study. The final KPI check reads the CSVs currently under the results directory.

## Live run

1. Open [Live DaceDSX reproduction](https://github.com/sundog-520/Flexibility-DaceDSX/actions/workflows/live.yml). With write access, choose **Run workflow**, select the revision by branch and start the run. For an independent run in a fork, enable Actions there and use the fork's workflow page. Manual dispatch requires the workflow on the default branch. A push to `ci/live-cosimulation` also triggers it.
2. Review the **grid** job. Ubuntu 24.04, Python 3.11 and Java 11 are used. The workflow moves the archived results outside the checkout, regenerates the no-control baseline, then builds JavaBaseWrapper, SimService and SendScenarioObject with Maven.
3. Kafka and Schema Registry run in Docker on the runner. The workflow sends the seven scenarios individually, starting with peak shaving. The two synchronized participants exchange dispatch and feedback, while the event-driven controller publishes requests.
4. Download the `live-evidence-<attempt>` artifact within 14 days. Record the run URL, commit, package list, service and wrapper logs, Kafka topics, schema subjects and fresh CSVs. Keep each run separate. Failed jobs can upload partial artifacts, so confirm that the job succeeded.

## Acceptance checks

- The baseline and each controlled case must contain exactly steps 0 through 5 in order. All 48 AC solutions must converge.
- Each controlled case must have six controller requests matching the CSV within 0.00001 kW. The workflow checks grid import, network loading, voltage extrema, calculated and communicated bounds, requests, planned power and delivered power where applicable. Absolute tolerances are 0.00001 p.u. for voltages, 0.001 percentage points for loading and 0.001 kW for power.
- The comparison scripts rebuild the tables from the newly generated baseline and wrapper logs. The last call to `verify.py` checks selected metrics in Tables 4.1–4.3 against the report. Its stock message about archived data describes that script in isolation. Inspect the preceding steps and fresh outputs to establish that the live simulation ran.
- In [run 50132093456](https://github.com/sundog-520/Flexibility-DaceDSX/actions/runs/50132093456), the largest absolute difference in grid import across 48 rows was about 5.44 × 10⁻¹² kW. Future runs should use the acceptance tolerances above.

## Inputs and interpretation

The [scenario files](../DaceDSX-main/_data/scenarios/) choose controllers and disturbances. The [resources](../DaceDSX-main/_data/resources/) contain the device configuration and separate network inputs for the baseline and controlled cases. Model steps represent one hour. DaceDSX uses logical ticks 0 to 6000 with a step length of 1000. Do not interpret ticks as wall-clock runtime.

Target error measures the distance between grid import and 60 kW. Delivery error compares planned with delivered fleet power. Communication error compares communicated with locally calculated bounds. Grid import includes the background network and losses.

When changing the grid or horizon, regenerate the background profile in the controller and document the new inputs. Keep the published reference data intact. The workflow pins major dependencies, but some transitive packages and runner software can change. Compare package lists if results drift.
