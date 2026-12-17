import csv
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt


BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results_all_der"


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    fleet_rows = read_csv(
        RESULTS_DIR / "all_der_fleet_results.csv"
    )
    der_rows = read_csv(
        RESULTS_DIR / "all_der_results.csv"
    )

    # 1) Aggregate flexibility
    steps = [int(r["step"]) for r in fleet_rows]
    p_min = [float(r["aggregate_p_min_kw"]) for r in fleet_rows]
    p_max = [float(r["aggregate_p_max_kw"]) for r in fleet_rows]
    request = [float(r["aggregate_request_kw"]) for r in fleet_rows]
    setpoint = [float(r["aggregate_setpoint_kw"]) for r in fleet_rows]

    plt.figure(figsize=(9, 5))
    plt.fill_between(
        steps, p_min, p_max, alpha=0.2,
        label="Aggregated feasible flexibility"
    )
    plt.plot(steps, p_min, linestyle="--", label="Aggregate P_min")
    plt.plot(steps, p_max, linestyle="--", label="Aggregate P_max")
    plt.plot(steps, request, marker="o", label="Aggregate request")
    plt.plot(steps, setpoint, marker="s", label="Aggregate setpoint")
    plt.axhline(0, linewidth=0.8)
    plt.xlabel("Simulation step")
    plt.ylabel("Power [kW]")
    plt.title("STEP 05 Aggregated Flexibility Across Five DER Types")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(
        RESULTS_DIR / "all_der_aggregate_flexibility.png",
        dpi=160,
    )
    plt.close()

    # Group by DER
    grouped = defaultdict(list)
    for row in der_rows:
        grouped[row["der_id"]].append(row)

    # 2) Individual setpoints
    plt.figure(figsize=(9, 5))
    for der_id, rows in grouped.items():
        rows = sorted(rows, key=lambda r: int(r["step"]))
        plt.plot(
            [int(r["step"]) for r in rows],
            [float(r["setpoint_kw"]) for r in rows],
            marker="o",
            label=der_id,
        )
    plt.axhline(0, linewidth=0.8)
    plt.xlabel("Simulation step")
    plt.ylabel("DER setpoint [kW]")
    plt.title("Disaggregated Setpoints Across All DER Types")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(
        RESULTS_DIR / "all_der_setpoints.png",
        dpi=160,
    )
    plt.close()

    # 3) Storage SOC only
    plt.figure(figsize=(9, 5))
    for der_id, rows in grouped.items():
        rows = sorted(rows, key=lambda r: int(r["step"]))
        if rows[0]["soc_before"] == "":
            continue

        x = [0] + [int(r["step"]) + 1 for r in rows]
        y = [float(rows[0]["soc_before"]) * 100] + [
            float(r["soc_after"]) * 100
            for r in rows
        ]
        plt.plot(x, y, marker="o", label=der_id)

    plt.xlabel("Simulation step")
    plt.ylabel("SOC [%]")
    plt.title("SOC of Storage-Based DERs")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(
        RESULTS_DIR / "storage_soc.png",
        dpi=160,
    )
    plt.close()

    # 4) Profile-based DER baseline vs setpoint
    plt.figure(figsize=(9, 5))
    for der_id, rows in grouped.items():
        rows = sorted(rows, key=lambda r: int(r["step"]))
        der_type = rows[0]["der_type"]
        if der_type not in {"pv", "household_load", "heat_pump"}:
            continue

        x = [int(r["step"]) for r in rows]
        baseline = [float(r["baseline_power_kw"]) for r in rows]
        actual = [float(r["setpoint_kw"]) for r in rows]

        plt.plot(
            x, baseline,
            linestyle="--",
            label=f"{der_id} baseline"
        )
        plt.plot(
            x, actual,
            marker="o",
            label=f"{der_id} setpoint"
        )

    plt.axhline(0, linewidth=0.8)
    plt.xlabel("Simulation step")
    plt.ylabel("Power [kW]")
    plt.title("PV, Household Load and Heat-Pump Operation")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(
        RESULTS_DIR / "profile_der_operation.png",
        dpi=160,
    )
    plt.close()

    print("Plots created:")
    for name in [
        "all_der_aggregate_flexibility.png",
        "all_der_setpoints.png",
        "storage_soc.png",
        "profile_der_operation.png",
    ]:
        print(f"- {RESULTS_DIR / name}")


if __name__ == "__main__":
    main()
