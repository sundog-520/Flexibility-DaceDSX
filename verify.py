"""Portable checks. Run with python verify.py from any working directory."""
import csv
import importlib
import inspect
import json
import os
from pathlib import Path
from statistics import mean
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
if not __debug__:
    raise RuntimeError("Enable assertions (remove -O or PYTHONOPTIMIZE)")
count = 0
for path in sorted(ROOT.glob("tests*.py")):
    module = importlib.import_module(path.stem)
    for name, function in inspect.getmembers(module, inspect.isfunction):
        if name.startswith("test_") and function.__module__ == module.__name__:
            function()
            count += 1
assert count >= 65, count
print(count, "test functions passed", flush=True)
for script in ["scripts/validate_step06_native.py", "all_der_usecase.py"]:
    subprocess.run([sys.executable, script], check=True)

def read(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

fleet = read("results_all_der/all_der_fleet_results.csv")
devices = read("results_all_der/all_der_results.csv")
assert len(fleet) == 6 and len(devices) == 30
for i, row in enumerate(fleet):
    part = [r for r in devices if int(r["step"]) == i]
    assert len(part) == 5 and len({r["der_id"] for r in part}) == 5
    for r in part:
        assert float(r["p_min_kw"]) - 1e-6 <= float(r["setpoint_kw"]) <= float(r["p_max_kw"]) + 1e-6
    accepted = float(row["aggregate_setpoint_kw"])
    assert abs(sum(float(r["setpoint_kw"]) for r in part) - accepted) < 1e-5
    assert abs(accepted - max(float(row["aggregate_p_min_kw"]), min(float(row["aggregate_request_kw"]),float(row["aggregate_p_max_kw"])))) < 1e-5
print("Standalone: 6 fleet steps and 30 device setpoints checked.")

def check(file, key, expected, metrics):
    data = read(ROOT / "DaceDSX-main/_data/results" / file)
    assert {r[key] for r in data} == set(expected)
    for name, reference in expected.items():
        rows = [r for r in data if r[key] == name]
        assert sorted(int(r["step"]) for r in rows) == list(range(6))
        values = list(zip(*(metrics(r) for r in rows)))
        actual = tuple(stat(col) for col in values for stat in (mean, max))
        print(name, tuple(round(v, 3) for v in actual))
        for index, value in enumerate(reference):
            if value is not None:
                assert abs(actual[index] - value) <= 0.000501, (name, index, actual, reference)

print("Table 4.1: grid import mean and maximum (kW)")
check("step08_all_strategies/per_step_comparison.csv", "strategy", {
    "No-Flex": (67.223,69.879), "Midpoint": (71.466,79.654),
    "Greedy-Min-Import": (49.049,60.057), "Peak-Shaving-60kW": (59.965,60.002)
}, lambda r: (float(r["grid_import_kw"]),))

def errors(r):
    return abs(float(r["grid_import_kw"])-60), abs(float(r["planned_kw"])-float(r["delivered_kw"]))

print("Table 4.2: absolute target and delivery errors, mean and maximum (kW)")
check("step09_uncertainty_comparison/uncertainty_per_step.csv","scenario",{
    "Normal": (.035,.076,0,0), "Battery-Derating": (.872,2.559,.846,2.560),
    "EV-Dropout": (1.392,4.371,1.367,4.388)
}, errors)
print("Table 4.3: absolute target, delivery and lower/upper bound errors, mean and maximum (kW)")
check("step10_communication_comparison/communication_per_step.csv","scenario",{
    "Normal": (.035,None,0,0,None,0,None,0),
    "One-Step-Delay": (.035,None,0,0,None,24.732,None,7.600),
    "Packet-Loss": (.035,None,0,0,None,22.341,None,4.900)
}, lambda r: (*errors(r), *(abs(float(r["comm_p_"+k+"_kw"])-float(r["calc_p_"+k+"_kw"])) for k in ("min","max"))))
print("Archived KPI checks passed. No live Kafka or grid run performed.")
