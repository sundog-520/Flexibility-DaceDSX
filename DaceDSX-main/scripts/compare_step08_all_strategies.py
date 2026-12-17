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
    / "step08_all_strategies"
)

OUTPUT.mkdir(
    parents=True,
    exist_ok=True,
)


# ============================================================
# Input files
# ============================================================

BASELINE_CSV = (
    ROOT
    / "_data"
    / "results"
    / "step08a_no_flex_baseline_01"
    / "step08a_no_flex_results.csv"
)

LOGS = {
    "Midpoint":
        ROOT
        / "FlexAbilityWrapper"
        / "logs"
        / "flex_grid_midpoint_controller_smoke_06_FlexAbilityWrapper0.runlog",

    "Greedy-Min-Import":
        ROOT
        / "FlexAbilityWrapper"
        / "logs"
        / "step08b_grid_min_import_01_FlexAbilityWrapper0.runlog",

    "Peak-Shaving-60kW":
        ROOT
        / "FlexAbilityWrapper"
        / "logs"
        / "step08b_peak_shaving_60kw_01_FlexAbilityWrapper0.runlog",
}


# ============================================================
# Baseline
# ============================================================

baseline_raw = pd.read_csv(
    BASELINE_CSV
)

baseline = pd.DataFrame({
    "strategy":
        "No-Flex",

    "step":
        baseline_raw["step"],

    "grid_import_kw":
        baseline_raw["grid_import_kw"],

    "bus2_voltage_pu":
        baseline_raw["bus2_voltage_pu"],

    "line1_loading_percent":
        baseline_raw[
            "line1_loading_percent"
        ],

    "trafo_loading_percent":
        baseline_raw[
            "trafo_loading_percent"
        ],

    "p_min_kw":
        float("nan"),

    "p_max_kw":
        float("nan"),

    "request_kw":
        float("nan"),

    "planned_kw":
        float("nan"),

    "delivered_kw":
        float("nan"),
})


# ============================================================
# Dynamic strategy log parser
# ============================================================

feedback_pattern = re.compile(
    r"STEP07E: received applied feedback "
    r"step (\d+): (.*)"
)

track_pattern = re.compile(
    r"STEP07F TRACK step (\d+) \| "
    r"CALC=\[([-0-9.eE]+), ([-0-9.eE]+)\] kW "
    r"\| COMM=\[[-0-9.eE]+, [-0-9.eE]+\] kW "
    r"\| REQ=([-0-9.eE]+) kW "
    r"\| PLAN=([-0-9.eE]+) kW "
    r"\| DELIV=([-0-9.eE]+) kW"
)


def parse_strategy(
    strategy,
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

                "request_kw":
                    float(m.group(4)),

                "planned_kw":
                    float(m.group(5)),

                "delivered_kw":
                    float(m.group(6)),
            }

    rows = []

    for step in range(6):

        if step not in feedback:
            raise RuntimeError(
                f"{strategy}: missing feedback "
                f"for step {step}"
            )

        if step not in tracking:
            raise RuntimeError(
                f"{strategy}: missing STEP07F TRACK "
                f"for step {step}"
            )

        row = {
            "strategy":
                strategy,

            "step":
                step,
        }

        row.update(
            feedback[step]
        )

        row.update(
            tracking[step]
        )

        rows.append(row)

    return pd.DataFrame(rows)


frames = [
    baseline
]

for strategy, logfile in LOGS.items():

    if not logfile.exists():
        raise FileNotFoundError(
            logfile
        )

    frames.append(
        parse_strategy(
            strategy,
            logfile,
        )
    )


df = pd.concat(
    frames,
    ignore_index=True,
)


# ============================================================
# Save per-step results
# ============================================================

PER_STEP = (
    OUTPUT
    / "per_step_comparison.csv"
)

df.to_csv(
    PER_STEP,
    index=False,
)


# ============================================================
# Strategy-level summary
# ============================================================

summary_rows = []

strategy_order = [
    "No-Flex",
    "Midpoint",
    "Greedy-Min-Import",
    "Peak-Shaving-60kW",
]


for strategy in strategy_order:

    d = df[
        df["strategy"] == strategy
    ].copy()

    row = {
        "strategy":
            strategy,

        "mean_grid_import_kw":
            d[
                "grid_import_kw"
            ].mean(),

        "max_grid_import_kw":
            d[
                "grid_import_kw"
            ].max(),

        "min_grid_import_kw":
            d[
                "grid_import_kw"
            ].min(),

        "max_line1_loading_percent":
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

        "bus2_voltage_range_pu":
            (
                d[
                    "bus2_voltage_pu"
                ].max()
                -
                d[
                    "bus2_voltage_pu"
                ].min()
            ),
    }

    if strategy != "No-Flex":

        row[
            "mean_abs_delivery_error_kw"
        ] = (
            (
                d["planned_kw"]
                -
                d["delivered_kw"]
            )
            .abs()
            .mean()
        )

        row[
            "final_p_min_kw"
        ] = float(
            d.iloc[-1]["p_min_kw"]
        )

        row[
            "final_p_max_kw"
        ] = float(
            d.iloc[-1]["p_max_kw"]
        )

    else:

        row[
            "mean_abs_delivery_error_kw"
        ] = float("nan")

        row[
            "final_p_min_kw"
        ] = float("nan")

        row[
            "final_p_max_kw"
        ] = float("nan")

    summary_rows.append(row)


summary = pd.DataFrame(
    summary_rows
)

SUMMARY_CSV = (
    OUTPUT
    / "strategy_summary.csv"
)

summary.to_csv(
    SUMMARY_CSV,
    index=False,
)


# ============================================================
# Peak-shaving target tracking
# ============================================================

peak = df[
    df["strategy"]
    == "Peak-Shaving-60kW"
].copy()

peak[
    "target_error_kw"
] = (
    peak["grid_import_kw"]
    - 60.0
)

peak[
    "abs_target_error_kw"
] = (
    peak[
        "target_error_kw"
    ].abs()
)

PEAK_TARGET_CSV = (
    OUTPUT
    / "peak_shaving_target_tracking.csv"
)

peak.to_csv(
    PEAK_TARGET_CSV,
    index=False,
)


# ============================================================
# Text summary
# ============================================================

no_flex = summary[
    summary["strategy"]
    == "No-Flex"
].iloc[0]

peak_s = summary[
    summary["strategy"]
    == "Peak-Shaving-60kW"
].iloc[0]


mean_reduction = (
    (
        no_flex[
            "mean_grid_import_kw"
        ]
        -
        peak_s[
            "mean_grid_import_kw"
        ]
    )
    /
    no_flex[
        "mean_grid_import_kw"
    ]
    * 100.0
)

peak_reduction = (
    (
        no_flex[
            "max_grid_import_kw"
        ]
        -
        peak_s[
            "max_grid_import_kw"
        ]
    )
    /
    no_flex[
        "max_grid_import_kw"
    ]
    * 100.0
)

target_mae = peak[
    "abs_target_error_kw"
].mean()

target_max_error = peak[
    "abs_target_error_kw"
].max()


text_summary = f"""STEP08 CONTROL STRATEGY COMPARISON
==================================

Strategies:
1. No-Flex
2. Midpoint
3. Greedy-Min-Import
4. Peak-Shaving-60kW

Simulation steps:
6

PEAK-SHAVING VS NO-FLEX
-----------------------

Mean grid-import reduction:
{mean_reduction:.3f} %

Maximum grid-import reduction:
{peak_reduction:.3f} %

Peak-shaving target:
60.000000 kW

Mean absolute target error:
{target_mae:.6f} kW

Maximum absolute target error:
{target_max_error:.6f} kW

INTERPRETATION
--------------

No-Flex:
No centralized flexibility management.

Midpoint:
Demonstrates a real-time closed-loop controller,
but has no explicit grid objective.

Greedy-Min-Import:
Aggressively selects the minimum feasible
aggregate DER power. It strongly reduces
grid import but consumes flexibility early
and can increase local voltage.

Peak-Shaving-60kW:
Uses only the flexibility required to track
a 60 kW grid-import target. It provides a
more balanced compromise between peak
reduction, network loading, voltage behavior,
and preservation of future flexibility.
"""

SUMMARY_TXT = (
    OUTPUT
    / "summary.txt"
)

SUMMARY_TXT.write_text(
    text_summary
)


# ============================================================
# Figures
# ============================================================

plots = [
    (
        "grid_import_kw",
        "Grid Import",
        "Power [kW]",
        "01_grid_import_all_strategies.png",
    ),

    (
        "bus2_voltage_pu",
        "Bus 2 Voltage",
        "Voltage [pu]",
        "02_bus2_voltage_all_strategies.png",
    ),

    (
        "line1_loading_percent",
        "Line 1 Loading",
        "Loading [%]",
        "03_line1_loading_all_strategies.png",
    ),

    (
        "trafo_loading_percent",
        "Transformer Loading",
        "Loading [%]",
        "04_trafo_loading_all_strategies.png",
    ),
]


for (
    metric,
    title,
    ylabel,
    filename,
) in plots:

    plt.figure(
        figsize=(9, 5)
    )

    for strategy in strategy_order:

        d = df[
            df["strategy"]
            == strategy
        ]

        plt.plot(
            d["step"],
            d[metric],
            marker="o",
            label=strategy,
        )

    if metric == "grid_import_kw":

        plt.axhline(
            60.0,
            linestyle="--",
            label="60 kW target",
        )

    plt.xlabel(
        "Simulation step"
    )

    plt.ylabel(
        ylabel
    )

    plt.title(
        f"STEP08 – {title}"
    )

    plt.grid(True)

    plt.legend()

    plt.tight_layout()

    plt.savefig(
        OUTPUT / filename,
        dpi=200,
    )

    plt.close()


# ============================================================
# Flexibility preservation figure
# ============================================================

plt.figure(
    figsize=(9, 5)
)

for strategy in [
    "Midpoint",
    "Greedy-Min-Import",
    "Peak-Shaving-60kW",
]:

    d = df[
        df["strategy"]
        == strategy
    ]

    plt.plot(
        d["step"],
        d["p_min_kw"],
        marker="o",
        label=strategy,
    )

plt.axhline(
    0,
    linewidth=0.8,
)

plt.xlabel(
    "Simulation step"
)

plt.ylabel(
    "Aggregate lower flexibility bound p_min [kW]"
)

plt.title(
    "STEP08 – Preservation of Downward Flexibility"
)

plt.grid(True)

plt.legend()

plt.tight_layout()

plt.savefig(
    OUTPUT
    / "05_flexibility_preservation.png",
    dpi=200,
)

plt.close()


# ============================================================
# Console output
# ============================================================

print()
print(text_summary)

print()
print("STRATEGY SUMMARY")
print("================")
print(
    summary.to_string(
        index=False
    )
)

print()
print("PEAK-SHAVING TARGET TRACKING")
print("============================")
print(
    peak[
        [
            "step",
            "grid_import_kw",
            "target_error_kw",
            "abs_target_error_kw",
        ]
    ].to_string(
        index=False
    )
)

print()
print("Results written to:")
print(OUTPUT)
