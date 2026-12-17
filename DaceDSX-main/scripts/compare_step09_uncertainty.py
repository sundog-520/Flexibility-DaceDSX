from pathlib import Path
import ast
import re

import pandas as pd
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]

OUTPUT = (
    ROOT
    / "_data"
    / "results"
    / "step09_uncertainty_comparison"
)

OUTPUT.mkdir(
    parents=True,
    exist_ok=True,
)


LOGS = {
    "Normal":
        ROOT
        / "FlexAbilityWrapper"
        / "logs"
        / "step08b_peak_shaving_60kw_01_FlexAbilityWrapper0.runlog",

    "EV-Dropout":
        ROOT
        / "FlexAbilityWrapper"
        / "logs"
        / "step09a_ev_dropout_01_FlexAbilityWrapper0.runlog",

    "Battery-Derating":
        ROOT
        / "FlexAbilityWrapper"
        / "logs"
        / "step09b_battery_derating_01_FlexAbilityWrapper0.runlog",
}


feedback_pattern = re.compile(
    r"STEP07E: received applied feedback "
    r"step (\d+): (.*)"
)

track_pattern = re.compile(
    r"STEP07F TRACK step (\d+) \| "
    r"CALC=\[([-0-9.eE]+), ([-0-9.eE]+)\] kW "
    r"\| COMM=\[([-0-9.eE]+), ([-0-9.eE]+)\] kW "
    r"\| REQ=([-0-9.eE]+) kW "
    r"\| PLAN=([-0-9.eE]+) kW "
    r"\| DELIV=([-0-9.eE]+) kW "
    r"\| Ecomm=\[([-0-9.eE]+), ([-0-9.eE]+)\] kW "
    r"\| Edelivery=([-0-9.eE]+) kW"
)


def parse_log(
    scenario,
    logfile,
):
    feedback = {}
    tracking = {}

    for line in logfile.read_text().splitlines():

        m = feedback_pattern.search(line)

        if m:
            step = int(m.group(1))

            payload = ast.literal_eval(
                m.group(2)
            )

            grid = payload["grid"]

            feedback[step] = {
                "grid_import_kw":
                    float(
                        grid["grid_import_kw"]
                    ),

                "bus2_voltage_pu":
                    float(
                        grid["bus2_voltage_pu"]
                    ),

                "line1_loading_percent":
                    float(
                        grid[
                            "line1_loading_percent"
                        ]
                    ),

                "trafo_loading_percent":
                    float(
                        grid[
                            "trafo_loading_percent"
                        ]
                    ),
            }

        m = track_pattern.search(line)

        if m:
            step = int(m.group(1))

            tracking[step] = {
                "p_min_kw":
                    float(m.group(2)),

                "p_max_kw":
                    float(m.group(3)),

                "comm_p_min_kw":
                    float(m.group(4)),

                "comm_p_max_kw":
                    float(m.group(5)),

                "request_kw":
                    float(m.group(6)),

                "planned_kw":
                    float(m.group(7)),

                "delivered_kw":
                    float(m.group(8)),

                "ecomm_min_kw":
                    float(m.group(9)),

                "ecomm_max_kw":
                    float(m.group(10)),

                "edelivery_kw":
                    float(m.group(11)),
            }

    rows = []

    for step in range(6):

        if step not in feedback:
            raise RuntimeError(
                f"{scenario}: missing feedback "
                f"at step {step}"
            )

        if step not in tracking:
            raise RuntimeError(
                f"{scenario}: missing tracking "
                f"at step {step}"
            )

        row = {
            "scenario":
                scenario,

            "step":
                step,
        }

        row.update(
            feedback[step]
        )

        row.update(
            tracking[step]
        )

        row[
            "target_error_kw"
        ] = (
            row["grid_import_kw"]
            - 60.0
        )

        row[
            "abs_target_error_kw"
        ] = abs(
            row["target_error_kw"]
        )

        row[
            "abs_delivery_error_kw"
        ] = abs(
            row["edelivery_kw"]
        )

        rows.append(row)

    return pd.DataFrame(rows)


frames = []

for scenario, logfile in LOGS.items():

    if not logfile.exists():
        raise FileNotFoundError(
            logfile
        )

    frames.append(
        parse_log(
            scenario,
            logfile,
        )
    )


df = pd.concat(
    frames,
    ignore_index=True,
)


# ============================================================
# Save per-step data
# ============================================================

df.to_csv(
    OUTPUT
    / "uncertainty_per_step.csv",
    index=False,
)


# ============================================================
# Scenario summary
# ============================================================

scenario_order = [
    "Normal",
    "Battery-Derating",
    "EV-Dropout",
]

summary_rows = []

for scenario in scenario_order:

    d = df[
        df["scenario"]
        == scenario
    ]

    summary_rows.append({
        "scenario":
            scenario,

        "mean_grid_import_kw":
            d[
                "grid_import_kw"
            ].mean(),

        "max_grid_import_kw":
            d[
                "grid_import_kw"
            ].max(),

        "mean_abs_target_error_kw":
            d[
                "abs_target_error_kw"
            ].mean(),

        "max_abs_target_error_kw":
            d[
                "abs_target_error_kw"
            ].max(),

        "mean_abs_delivery_error_kw":
            d[
                "abs_delivery_error_kw"
            ].mean(),

        "max_abs_delivery_error_kw":
            d[
                "abs_delivery_error_kw"
            ].max(),

        "max_line_loading_percent":
            d[
                "line1_loading_percent"
            ].max(),

        "max_trafo_loading_percent":
            d[
                "trafo_loading_percent"
            ].max(),

        "bus2_voltage_min_pu":
            d[
                "bus2_voltage_pu"
            ].min(),

        "bus2_voltage_max_pu":
            d[
                "bus2_voltage_pu"
            ].max(),

        "final_p_min_kw":
            d.iloc[-1][
                "p_min_kw"
            ],
    })


summary = pd.DataFrame(
    summary_rows
)

summary.to_csv(
    OUTPUT
    / "uncertainty_summary.csv",
    index=False,
)


# ============================================================
# Human-readable summary
# ============================================================

normal = summary[
    summary["scenario"]
    == "Normal"
].iloc[0]

battery = summary[
    summary["scenario"]
    == "Battery-Derating"
].iloc[0]

ev = summary[
    summary["scenario"]
    == "EV-Dropout"
].iloc[0]


text_summary = f"""STEP09 UNCERTAINTY COMPARISON
==============================

Scenarios:
1. Normal Peak-Shaving
2. Battery 50% Derating at steps 2 and 3
3. EV Dropout at steps 2 and 3

60 kW TARGET TRACKING
---------------------

Normal:
Mean absolute target error:
{normal['mean_abs_target_error_kw']:.6f} kW

Maximum absolute target error:
{normal['max_abs_target_error_kw']:.6f} kW


Battery Derating:
Mean absolute target error:
{battery['mean_abs_target_error_kw']:.6f} kW

Maximum absolute target error:
{battery['max_abs_target_error_kw']:.6f} kW


EV Dropout:
Mean absolute target error:
{ev['mean_abs_target_error_kw']:.6f} kW

Maximum absolute target error:
{ev['max_abs_target_error_kw']:.6f} kW


DELIVERY ERROR
--------------

Normal mean absolute delivery error:
{normal['mean_abs_delivery_error_kw']:.6f} kW

Battery Derating mean absolute delivery error:
{battery['mean_abs_delivery_error_kw']:.6f} kW

EV Dropout mean absolute delivery error:
{ev['mean_abs_delivery_error_kw']:.6f} kW


FUTURE FLEXIBILITY
------------------

Normal final p_min:
{normal['final_p_min_kw']:.6f} kW

Battery Derating final p_min:
{battery['final_p_min_kw']:.6f} kW

EV Dropout final p_min:
{ev['final_p_min_kw']:.6f} kW


INTERPRETATION
--------------

The deterministic peak-shaving case tracks the
60 kW grid-import target with very small error.

Battery derating introduces a continuous partial
delivery deviation. Planned and delivered
aggregate power differ, producing a moderate
grid-import target violation.

EV dropout represents a stronger binary
availability uncertainty. The unavailable EV
causes larger delivery and grid-import errors.

Because actual delivered power is fed back into
the FlexAbility state update, execution
uncertainties also modify the flexibility
available in later simulation steps.
"""

(
    OUTPUT
    / "summary.txt"
).write_text(
    text_summary
)


# ============================================================
# Plots
# ============================================================

def make_plot(
    metric,
    ylabel,
    title,
    filename,
    target_line=None,
):

    plt.figure(
        figsize=(9, 5)
    )

    for scenario in scenario_order:

        d = df[
            df["scenario"]
            == scenario
        ]

        plt.plot(
            d["step"],
            d[metric],
            marker="o",
            label=scenario,
        )

    if target_line is not None:

        plt.axhline(
            target_line,
            linestyle="--",
            label=f"Target = {target_line}",
        )

    plt.xlabel(
        "Simulation step"
    )

    plt.ylabel(
        ylabel
    )

    plt.title(
        title
    )

    plt.grid(True)

    plt.legend()

    plt.tight_layout()

    plt.savefig(
        OUTPUT / filename,
        dpi=200,
    )

    plt.close()


make_plot(
    "grid_import_kw",
    "Grid import [kW]",
    "STEP09 – Grid Import under Uncertainty",
    "01_grid_import_uncertainty.png",
    target_line=60.0,
)

make_plot(
    "abs_target_error_kw",
    "Absolute target error [kW]",
    "STEP09 – Grid-Import Target Tracking Error",
    "02_target_error_uncertainty.png",
)

make_plot(
    "abs_delivery_error_kw",
    "Absolute delivery error [kW]",
    "STEP09 – Planned vs Delivered Power Error",
    "03_delivery_error_uncertainty.png",
)

make_plot(
    "p_min_kw",
    "Aggregate p_min [kW]",
    "STEP09 – Downward Flexibility Trajectory",
    "04_flexibility_trajectory_uncertainty.png",
)

make_plot(
    "bus2_voltage_pu",
    "Bus 2 voltage [pu]",
    "STEP09 – Bus 2 Voltage under Uncertainty",
    "05_bus2_voltage_uncertainty.png",
)


print()
print(text_summary)

print()
print("UNCERTAINTY SUMMARY")
print("===================")

print(
    summary.to_string(
        index=False
    )
)

print()
print("PER-STEP TARGET / DELIVERY ERRORS")
print("=================================")

print(
    df[
        [
            "scenario",
            "step",
            "grid_import_kw",
            "target_error_kw",
            "edelivery_kw",
            "p_min_kw",
        ]
    ].to_string(
        index=False
    )
)

print()
print("Results written to:")
print(OUTPUT)
