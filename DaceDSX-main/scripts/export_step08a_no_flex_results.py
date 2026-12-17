from pathlib import Path
import sys

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(
    0,
    str(ROOT / "pandapowerWrapper")
)

from pandapowerApi import pandapowerAPI


NETWORK = (
    ROOT
    / "_data"
    / "resources"
    / "step08a_no_flex_6step"
    / "network.json"
)

OUTPUT = (
    ROOT
    / "_data"
    / "results"
    / "step08a_no_flex_baseline_01"
)

OUTPUT.mkdir(
    parents=True,
    exist_ok=True,
)


api = pandapowerAPI(
    network_path=str(NETWORK),
    timesync=None,
    consumer=None,
    producer=None,
    scenarioID="step08a_no_flex_baseline_01",
    other_instance_topics=[],
    instanceID="PandapowerNoFlex",
    step_length=1000,
    simulationEnd=6,
    parameters={},
)

api.init([])


rows = []

for step in range(6):

    api.prepareStep(step)
    api.step(step)

    if not api.network.converged:
        raise RuntimeError(
            f"Power flow did not converge at step {step}"
        )

    net = api.network

    row = {
        "step": step,

        # Background grid
        "background_load1_kw":
            float(net.load.at[0, "p_mw"]) * 1000,

        "background_load2_kw":
            float(net.load.at[1, "p_mw"]) * 1000,

        "background_pv_kw":
            -float(net.sgen.at[0, "p_mw"]) * 1000,

        # Five DERs
        # Project convention:
        # + consumption
        # - generation
        "B1_kw":
            float(net.storage.at[0, "p_mw"]) * 1000,

        "EV1_kw":
            float(net.storage.at[1, "p_mw"]) * 1000,

        "PV1_kw":
            -float(net.sgen.at[1, "p_mw"]) * 1000,

        "H1_kw":
            float(net.load.at[2, "p_mw"]) * 1000,

        "HP1_kw":
            float(net.load.at[3, "p_mw"]) * 1000,

        # Grid metrics
        "bus1_voltage_pu":
            float(net.res_bus.at[1, "vm_pu"]),

        "bus2_voltage_pu":
            float(net.res_bus.at[2, "vm_pu"]),

        "voltage_min_pu":
            float(net.res_bus["vm_pu"].min()),

        "voltage_max_pu":
            float(net.res_bus["vm_pu"].max()),

        "line1_loading_percent":
            float(net.res_line.at[0, "loading_percent"]),

        "trafo_loading_percent":
            float(net.res_trafo.at[0, "loading_percent"]),

        "grid_import_kw":
            float(net.res_ext_grid.at[0, "p_mw"]) * 1000,

        "powerflow_converged":
            bool(net.converged),
    }

    rows.append(row)


df = pd.DataFrame(rows)

csv_file = (
    OUTPUT
    / "step08a_no_flex_results.csv"
)

df.to_csv(
    csv_file,
    index=False,
)


summary = f"""STEP08A NO-FLEX BASELINE SUMMARY
================================

Scenario:
step08a_no_flex_baseline_01

Simulation steps:
{len(df)}

Power-flow convergence:
{int(df["powerflow_converged"].sum())} / {len(df)}

Bus2 voltage:
minimum = {df["bus2_voltage_pu"].min():.6f} pu
maximum = {df["bus2_voltage_pu"].max():.6f} pu

Voltage across all buses:
minimum = {df["voltage_min_pu"].min():.6f} pu
maximum = {df["voltage_max_pu"].max():.6f} pu

Line1 loading:
maximum = {df["line1_loading_percent"].max():.6f} %

Transformer loading:
maximum = {df["trafo_loading_percent"].max():.6f} %

Grid import:
minimum = {df["grid_import_kw"].min():.6f} kW
maximum = {df["grid_import_kw"].max():.6f} kW

Baseline DER strategy:
B1  = idle
EV1 = uncontrolled charging, 7 kW steps 0-3
PV1 = full available PV generation
H1  = baseline household demand
HP1 = baseline heat-pump demand

FlexAbility aggregation:
disabled

Centralized controller:
disabled

Disaggregation:
disabled
"""

(OUTPUT / "summary.txt").write_text(
    summary
)

print()
print(summary)

print("Per-step results:")
print(
    df[
        [
            "step",
            "B1_kw",
            "EV1_kw",
            "PV1_kw",
            "H1_kw",
            "HP1_kw",
            "bus2_voltage_pu",
            "line1_loading_percent",
            "trafo_loading_percent",
            "grid_import_kw",
        ]
    ].to_string(index=False)
)

print()
print("CSV:")
print(csv_file)
