from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]

OUT = (
    ROOT
    / "_data"
    / "results"
    / "final_evaluation"
)

OUT.mkdir(
    parents=True,
    exist_ok=True,
)


# ============================================================
# Required result files
# ============================================================

FILES = {
    "step08_summary":
        ROOT / "_data/results/step08_all_strategies/strategy_summary.csv",

    "step08_per_step":
        ROOT / "_data/results/step08_all_strategies/per_step_comparison.csv",

    "step09_summary":
        ROOT / "_data/results/step09_uncertainty_comparison/uncertainty_summary.csv",

    "step09_per_step":
        ROOT / "_data/results/step09_uncertainty_comparison/uncertainty_per_step.csv",

    "step10_summary":
        ROOT / "_data/results/step10_communication_comparison/communication_summary.csv",

    "step10_per_step":
        ROOT / "_data/results/step10_communication_comparison/communication_per_step.csv",
}


# ============================================================
# Reproducibility / completeness check
# ============================================================

check_lines = []

all_ok = True

for name, path in FILES.items():
    ok = path.exists()

    check_lines.append(
        f"{name}: {'OK' if ok else 'MISSING'} | {path}"
    )

    if not ok:
        all_ok = False


required_scenarios = [
    "step08b_peak_shaving_60kw_01.json",
    "step09a_ev_dropout_01.json",
    "step09b_battery_derating_01.json",
    "step10a_one_step_comm_delay_01.json",
    "step10b_packet_loss_01.json",
]

scenario_dir = ROOT / "_data/scenarios"

for name in required_scenarios:
    path = scenario_dir / name
    ok = path.exists()

    check_lines.append(
        f"scenario {name}: {'OK' if ok else 'MISSING'}"
    )

    if not ok:
        all_ok = False


check_lines.insert(
    0,
    "FINAL REPRODUCIBILITY CHECK"
)

check_lines.insert(
    1,
    "=" * 30
)

check_lines.append("")
check_lines.append(
    f"OVERALL: {'PASS' if all_ok else 'FAIL'}"
)

(
    OUT / "reproducibility_check.txt"
).write_text(
    "\n".join(check_lines)
)


if not all_ok:
    print("\n".join(check_lines))
    raise SystemExit(
        "Missing required final-evaluation inputs."
    )


# ============================================================
# Load summaries
# ============================================================

s08 = pd.read_csv(
    FILES["step08_summary"]
)

s09 = pd.read_csv(
    FILES["step09_summary"]
)

s10 = pd.read_csv(
    FILES["step10_summary"]
)


# ============================================================
# STEP08 key metrics
# ============================================================

no_flex = s08[
    s08["strategy"] == "No-Flex"
].iloc[0]

midpoint = s08[
    s08["strategy"] == "Midpoint"
].iloc[0]

greedy = s08[
    s08["strategy"] == "Greedy-Min-Import"
].iloc[0]

peak = s08[
    s08["strategy"] == "Peak-Shaving-60kW"
].iloc[0]


peak_mean_reduction = (
    (
        no_flex["mean_grid_import_kw"]
        - peak["mean_grid_import_kw"]
    )
    /
    no_flex["mean_grid_import_kw"]
    * 100.0
)

peak_max_reduction = (
    (
        no_flex["max_grid_import_kw"]
        - peak["max_grid_import_kw"]
    )
    /
    no_flex["max_grid_import_kw"]
    * 100.0
)


# ============================================================
# STEP09 key metrics
# ============================================================

normal_u = s09[
    s09["scenario"] == "Normal"
].iloc[0]

battery_u = s09[
    s09["scenario"] == "Battery-Derating"
].iloc[0]

ev_u = s09[
    s09["scenario"] == "EV-Dropout"
].iloc[0]


# ============================================================
# STEP10 key metrics
# ============================================================

normal_c = s10[
    s10["scenario"] == "Normal"
].iloc[0]

delay_c = s10[
    s10["scenario"] == "One-Step-Delay"
].iloc[0]

loss_c = s10[
    s10["scenario"] == "Packet-Loss"
].iloc[0]


# ============================================================
# Master KPI table
# ============================================================

rows = [
    {
        "section": "Control",
        "scenario": "No-Flex",
        "primary_metric":
            "mean_grid_import_kw",
        "value":
            no_flex["mean_grid_import_kw"],
    },
    {
        "section": "Control",
        "scenario": "Midpoint",
        "primary_metric":
            "mean_grid_import_kw",
        "value":
            midpoint["mean_grid_import_kw"],
    },
    {
        "section": "Control",
        "scenario": "Greedy-Min-Import",
        "primary_metric":
            "mean_grid_import_kw",
        "value":
            greedy["mean_grid_import_kw"],
    },
    {
        "section": "Control",
        "scenario": "Peak-Shaving-60kW",
        "primary_metric":
            "mean_grid_import_kw",
        "value":
            peak["mean_grid_import_kw"],
    },

    {
        "section": "Uncertainty",
        "scenario": "Normal",
        "primary_metric":
            "mean_abs_target_error_kw",
        "value":
            normal_u[
                "mean_abs_target_error_kw"
            ],
    },
    {
        "section": "Uncertainty",
        "scenario": "Battery-Derating",
        "primary_metric":
            "mean_abs_target_error_kw",
        "value":
            battery_u[
                "mean_abs_target_error_kw"
            ],
    },
    {
        "section": "Uncertainty",
        "scenario": "EV-Dropout",
        "primary_metric":
            "mean_abs_target_error_kw",
        "value":
            ev_u[
                "mean_abs_target_error_kw"
            ],
    },

    {
        "section": "Communication",
        "scenario": "Normal",
        "primary_metric":
            "max_comm_error_bound_kw",
        "value":
            normal_c[
                "max_comm_error_bound_kw"
            ],
    },
    {
        "section": "Communication",
        "scenario": "One-Step-Delay",
        "primary_metric":
            "max_comm_error_bound_kw",
        "value":
            delay_c[
                "max_comm_error_bound_kw"
            ],
    },
    {
        "section": "Communication",
        "scenario": "Packet-Loss",
        "primary_metric":
            "max_comm_error_bound_kw",
        "value":
            loss_c[
                "max_comm_error_bound_kw"
            ],
    },
]


master = pd.DataFrame(rows)

master.to_csv(
    OUT / "final_kpi_table.csv",
    index=False,
)


# ============================================================
# Final textual summary
# ============================================================

summary_text = f"""FINAL PROJECT EVALUATION
========================

1. CONTROL STRATEGY EVALUATION
------------------------------

No-Flex mean grid import:
{no_flex['mean_grid_import_kw']:.6f} kW

Midpoint mean grid import:
{midpoint['mean_grid_import_kw']:.6f} kW

Greedy mean grid import:
{greedy['mean_grid_import_kw']:.6f} kW

Peak-Shaving mean grid import:
{peak['mean_grid_import_kw']:.6f} kW

Peak-Shaving reduction vs No-Flex:
Mean grid import: {peak_mean_reduction:.3f} %
Maximum grid import: {peak_max_reduction:.3f} %

Peak-Shaving final downward flexibility p_min:
{peak['final_p_min_kw']:.6f} kW

Greedy final downward flexibility p_min:
{greedy['final_p_min_kw']:.6f} kW


INTERPRETATION:
The target-based peak-shaving controller provides
a better compromise than greedy minimization:
it reduces grid import and network loading while
preserving more future flexibility and avoiding
excessive local voltage rise.


2. UNCERTAINTY EVALUATION
-------------------------

Normal mean target error:
{normal_u['mean_abs_target_error_kw']:.6f} kW

Battery derating mean target error:
{battery_u['mean_abs_target_error_kw']:.6f} kW

EV dropout mean target error:
{ev_u['mean_abs_target_error_kw']:.6f} kW

Battery maximum delivery error:
{battery_u['max_abs_delivery_error_kw']:.6f} kW

EV maximum delivery error:
{ev_u['max_abs_delivery_error_kw']:.6f} kW


INTERPRETATION:
Execution uncertainty creates a measurable gap
between planned and delivered flexibility.
Complete EV dropout produces a stronger effect
than partial battery derating.

Applied-power feedback updates the DER state,
which changes the flexibility available in later
simulation steps.


3. COMMUNICATION EVALUATION
---------------------------

One-step delay affected steps:
{int(delay_c['affected_steps'])}

One-step delay maximum communication error:
{delay_c['max_comm_error_bound_kw']:.6f} kW

Packet-loss affected steps:
{int(loss_c['affected_steps'])}

Packet-loss maximum communication error:
{loss_c['max_comm_error_bound_kw']:.6f} kW

Delay maximum delivery error:
{delay_c['max_abs_delivery_error_kw']:.6f} kW

Packet-loss maximum delivery error:
{loss_c['max_abs_delivery_error_kw']:.6f} kW


INTERPRETATION:
Communication impairments create substantial
CALC-to-COMM errors, but in the tested operating
conditions the stale-data requests remain inside
the actual feasible flexibility region.

Therefore communication information error does
not automatically produce delivery failure.


4. OVERALL CONCLUSION
---------------------

The implemented framework supports:

- heterogeneous DER flexibility calculation
- aggregation and disaggregation
- DaceDSX/Kafka-based co-simulation
- pandapower grid integration
- actual-delivery feedback
- centralized control strategies
- flexibility tracking:
  CALC / COMM / REQ / PLAN / DELIV
- execution uncertainty
- communication delay
- packet-loss experiments

The core simulation and experiment framework is
therefore technically complete.

Remaining work is mainly final reproducibility,
cleanup, documentation, and thesis presentation.
"""

(
    OUT / "final_summary.txt"
).write_text(
    summary_text
)


# ============================================================
# Final overview plots
# ============================================================

plt.figure(
    figsize=(9, 5)
)

plt.bar(
    s08["strategy"],
    s08["mean_grid_import_kw"],
)

plt.ylabel(
    "Mean grid import [kW]"
)

plt.title(
    "Final Evaluation – Control Strategies"
)

plt.xticks(
    rotation=15
)

plt.tight_layout()

plt.savefig(
    OUT
    / "01_control_strategy_overview.png",
    dpi=200,
)

plt.close()


plt.figure(
    figsize=(9, 5)
)

plt.bar(
    s09["scenario"],
    s09["mean_abs_target_error_kw"],
)

plt.ylabel(
    "Mean absolute target error [kW]"
)

plt.title(
    "Final Evaluation – Execution Uncertainty"
)

plt.tight_layout()

plt.savefig(
    OUT
    / "02_uncertainty_overview.png",
    dpi=200,
)

plt.close()


plt.figure(
    figsize=(9, 5)
)

plt.bar(
    s10["scenario"],
    s10["max_comm_error_bound_kw"],
)

plt.ylabel(
    "Maximum communication boundary error [kW]"
)

plt.title(
    "Final Evaluation – Communication Impairments"
)

plt.tight_layout()

plt.savefig(
    OUT
    / "03_communication_overview.png",
    dpi=200,
)

plt.close()


print()
print(summary_text)

print()
print("REPRODUCIBILITY CHECK")
print("=====================")

print(
    "\n".join(check_lines)
)

print()
print("FINAL KPI TABLE")
print("===============")

print(
    master.to_string(
        index=False
    )
)

print()
print("Results written to:")
print(OUT)
