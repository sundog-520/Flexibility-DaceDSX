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
    / "step10_communication_comparison"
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

    "One-Step-Delay":
        ROOT
        / "FlexAbilityWrapper"
        / "logs"
        / "step10a_one_step_comm_delay_01_FlexAbilityWrapper0.runlog",

    "Packet-Loss":
        ROOT
        / "FlexAbilityWrapper"
        / "logs"
        / "step10b_packet_loss_01_FlexAbilityWrapper0.runlog",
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
                "calc_p_min_kw":
                    float(m.group(2)),

                "calc_p_max_kw":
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
                f"step {step}"
            )

        if step not in tracking:
            raise RuntimeError(
                f"{scenario}: missing tracking "
                f"step {step}"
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
            "comm_error_l1_kw"
        ] = (
            abs(
                row["ecomm_min_kw"]
            )
            +
            abs(
                row["ecomm_max_kw"]
            )
        )

        row[
            "comm_error_max_bound_kw"
        ] = max(
            abs(
                row["ecomm_min_kw"]
            ),
            abs(
                row["ecomm_max_kw"]
            ),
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

df.to_csv(
    OUTPUT
    / "communication_per_step.csv",
    index=False,
)


scenario_order = [
    "Normal",
    "One-Step-Delay",
    "Packet-Loss",
]

summary_rows = []

for scenario in scenario_order:

    d = df[
        df["scenario"]
        == scenario
    ]

    affected = (
        d["comm_error_max_bound_kw"]
        > 1e-9
    ).sum()

    summary_rows.append({
        "scenario":
            scenario,

        "affected_steps":
            int(affected),

        "mean_abs_ecomm_min_kw":
            d[
                "ecomm_min_kw"
            ].abs().mean(),

        "max_abs_ecomm_min_kw":
            d[
                "ecomm_min_kw"
            ].abs().max(),

        "mean_abs_ecomm_max_kw":
            d[
                "ecomm_max_kw"
            ].abs().mean(),

        "max_abs_ecomm_max_kw":
            d[
                "ecomm_max_kw"
            ].abs().max(),

        "mean_comm_error_l1_kw":
            d[
                "comm_error_l1_kw"
            ].mean(),

        "max_comm_error_bound_kw":
            d[
                "comm_error_max_bound_kw"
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
                "edelivery_kw"
            ].abs().mean(),

        "max_abs_delivery_error_kw":
            d[
                "edelivery_kw"
            ].abs().max(),

        "mean_grid_import_kw":
            d[
                "grid_import_kw"
            ].mean(),

        "max_grid_import_kw":
            d[
                "grid_import_kw"
            ].max(),
    })


summary = pd.DataFrame(
    summary_rows
)

summary.to_csv(
    OUTPUT
    / "communication_summary.csv",
    index=False,
)


text_summary = """STEP10 COMMUNICATION IMPAIRMENT COMPARISON
==========================================

Scenarios:
1. Normal communication
2. One-step flexibility-information delay
3. Packet loss at steps 2 and 3 with
   last-known-value hold

INTERPRETATION
--------------

The communication impairments produce
non-zero differences between calculated
and communicated aggregate flexibility.

One-step delay affects every step after
the initial timestep.

Packet loss affects only the selected
loss steps and communication recovers
once a new packet is successfully received.

In the present experiment, the peak-shaving
requests remain inside the actual feasible
flexibility intervals despite stale
information.

Therefore:
- CALC != COMM
- Ecomm != 0
but:
- PLAN == DELIV
- Edelivery ~= 0
- the 60 kW grid-import target remains
  almost unchanged.

This demonstrates that communication
information error does not automatically
imply execution failure. The controller
shows robustness as long as the request
derived from stale information remains
physically feasible.
"""

(
    OUTPUT
    / "summary.txt"
).write_text(
    text_summary
)


def plot_metric(
    metric,
    ylabel,
    title,
    filename,
    target=None,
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

    if target is not None:
        plt.axhline(
            target,
            linestyle="--",
            label=f"Target = {target}",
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


plot_metric(
    "grid_import_kw",
    "Grid import [kW]",
    "STEP10 – Grid Import",
    "01_grid_import_communication.png",
    target=60.0,
)

plot_metric(
    "ecomm_min_kw",
    "Ecomm lower bound [kW]",
    "STEP10 – Lower-Bound Communication Error",
    "02_ecomm_min.png",
)

plot_metric(
    "ecomm_max_kw",
    "Ecomm upper bound [kW]",
    "STEP10 – Upper-Bound Communication Error",
    "03_ecomm_max.png",
)

plot_metric(
    "comm_error_max_bound_kw",
    "Maximum boundary error [kW]",
    "STEP10 – Communication Error Magnitude",
    "04_communication_error_magnitude.png",
)

plot_metric(
    "request_kw",
    "Controller request [kW]",
    "STEP10 – Controller Requests",
    "05_controller_request.png",
)


print()
print(text_summary)

print()
print("COMMUNICATION SUMMARY")
print("=====================")

print(
    summary.to_string(
        index=False
    )
)

print()
print("PER-STEP COMMUNICATION ERRORS")
print("=============================")

print(
    df[
        [
            "scenario",
            "step",
            "calc_p_min_kw",
            "comm_p_min_kw",
            "calc_p_max_kw",
            "comm_p_max_kw",
            "ecomm_min_kw",
            "ecomm_max_kw",
            "request_kw",
            "grid_import_kw",
        ]
    ].to_string(
        index=False
    )
)

print()
print("Results written to:")
print(OUTPUT)
