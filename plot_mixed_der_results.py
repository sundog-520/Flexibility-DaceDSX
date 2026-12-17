import csv
from collections import defaultdict
from pathlib import Path
import matplotlib.pyplot as plt


BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results_mixed_der"


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    fleet_rows = read_csv(RESULTS_DIR / "mixed_fleet_results.csv")
    der_rows = read_csv(RESULTS_DIR / "mixed_der_results.csv")

    steps = [int(r["step"]) for r in fleet_rows]
    p_min = [float(r["aggregate_p_min_kw"]) for r in fleet_rows]
    p_max = [float(r["aggregate_p_max_kw"]) for r in fleet_rows]
    request = [float(r["aggregate_request_kw"]) for r in fleet_rows]
    setpoint = [float(r["aggregate_setpoint_kw"]) for r in fleet_rows]

    plt.figure(figsize=(9, 5))
    plt.fill_between(steps, p_min, p_max, alpha=0.2,
                     label="Aggregated feasible flexibility")
    plt.plot(steps, p_min, linestyle="--", label="Aggregate P_min")
    plt.plot(steps, p_max, linestyle="--", label="Aggregate P_max")
    plt.plot(steps, request, marker="o", label="Aggregate request")
    plt.plot(steps, setpoint, marker="s", label="Aggregate setpoint")
    plt.axhline(0, linewidth=0.8)
    plt.xlabel("Simulation step")
    plt.ylabel("Power [kW]")
    plt.title("Mixed-DER Aggregated Flexibility")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "mixed_aggregate_flexibility.png", dpi=160)
    plt.close()

    grouped = defaultdict(list)
    for row in der_rows:
        grouped[row["der_id"]].append(row)

    plt.figure(figsize=(9, 5))
    for der_id, rows in grouped.items():
        rows = sorted(rows, key=lambda r: int(r["step"]))
        x = [0] + [int(r["step"]) + 1 for r in rows]
        y = [float(rows[0]["soc_before"]) * 100] + [
            float(r["soc_after"]) * 100 for r in rows
        ]
        plt.plot(x, y, marker="o", label=der_id)
    plt.xlabel("Simulation step")
    plt.ylabel("SOC [%]")
    plt.title("SOC of Stationary Batteries and EVs")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "mixed_der_soc.png", dpi=160)
    plt.close()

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
    plt.title("Disaggregated Setpoints Across Mixed DERs")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "mixed_der_setpoints.png", dpi=160)
    plt.close()

    ev_rows = [r for r in der_rows if r["der_type"] == "ev"]
    ev_grouped = defaultdict(list)
    for row in ev_rows:
        ev_grouped[row["der_id"]].append(row)

    plt.figure(figsize=(9, 4.5))
    for idx, (der_id, rows) in enumerate(sorted(ev_grouped.items())):
        rows = sorted(rows, key=lambda r: int(r["step"]))
        steps_ev = [int(r["step"]) for r in rows]
        available = [
            idx + (0.25 if r["available"].lower() == "true" else -0.25)
            for r in rows
        ]
        plt.step(steps_ev, available, where="mid", marker="o", label=der_id)
    plt.xlabel("Simulation step")
    plt.ylabel("EV availability track")
    plt.title("EV Connection Availability")
    plt.yticks([])
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "ev_availability.png", dpi=160)
    plt.close()

    print("Plots created:")
    for name in [
        "mixed_aggregate_flexibility.png",
        "mixed_der_soc.png",
        "mixed_der_setpoints.png",
        "ev_availability.png",
    ]:
        print(f"- {RESULTS_DIR / name}")


if __name__ == "__main__":
    main()
