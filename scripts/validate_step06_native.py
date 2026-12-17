from pathlib import Path
import json
import sys


ROOT = Path(__file__).resolve().parents[1]

required = [
    ROOT / "all_der_fleet.py",
    ROOT / "battery_usecase.py",
    ROOT / "ev_der.py",
    ROOT / "pv_der.py",
    ROOT / "household_load_der.py",
    ROOT / "heat_pump_der.py",
    ROOT / "DaceDSX-main" / "PythonBaseWrapper",
    ROOT / "DaceDSX-main" / "SimService",
    ROOT / "DaceDSX-main" / "pandapowerWrapper",
    ROOT / "DaceDSX-main" / "FlexAbilityWrapper" / "FlexAbilityWrapper.py",
    ROOT / "DaceDSX-main" / "FlexAbilityWrapper" / "FlexAbilityApi.py",
    ROOT / "DaceDSX-main" / "_data" / "executables" / "FlexAbilityWrapper" / "run.sh",
    ROOT / "DaceDSX-main" / "_data" / "resources" / "flexability_config.json",
    ROOT / "DaceDSX-main" / "_data" / "scenarios" / "step06_flexability_native_smoke.json",
]

missing = [str(p) for p in required if not p.exists()]
if missing:
    print("STEP 06 validation FAILED. Missing:")
    for p in missing:
        print("-", p)
    sys.exit(1)

scenario_path = (
    ROOT / "DaceDSX-main" / "_data" / "scenarios"
    / "step06_flexability_native_smoke.json"
)
scenario = json.loads(
    scenario_path.read_text(encoding="utf-8")
)

block = scenario["buildingBlocks"][0]
assert block["type"] == "FlexAbilityWrapper"
assert block["instanceID"] == "FlexAbilityWrapper0"
assert (
    scenario["execution"]["syncedParticipants"] == 1
)

print("STEP 06 native DaceDSX structure validation PASSED.")
