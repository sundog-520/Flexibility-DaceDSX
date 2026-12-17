import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
WRAPPER_DIR = ROOT / "DaceDSX-main" / "FlexAbilityWrapper"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(WRAPPER_DIR))

from FlexAbilityApi import FlexAbilityAPI


CONFIG = (
    ROOT
    / "DaceDSX-main"
    / "_data"
    / "resources"
    / "flexability_config.json"
)


def new_api():
    api = FlexAbilityAPI(
        CONFIG,
        step_length_ms=1000,
        scenario_id="test",
        instance_id="FlexAbilityWrapper0",
    )
    api.init()
    return api


def test_step0_aggregate_flexibility_matches_step05():
    api = new_api()
    prepared = api.prepareStep(0)
    assert round(
        prepared["aggregate_p_min_kw"], 2
    ) == -57.80
    assert round(
        prepared["aggregate_p_max_kw"], 2
    ) == 54.40


def test_step0_dispatch_matches_step05():
    api = new_api()
    api.prepareStep(0)
    result = api.step(0)
    assert result["aggregate_request_kw"] == 20.0
    assert round(
        result["aggregate_setpoint_kw"], 2
    ) == 20.00
    assert result["clipped"] is False


def test_post_step_updates_storage_state():
    api = new_api()
    before = api.prepareStep(0)["states_before"]
    api.step(0)
    after = api.postStep(0)["states_after"]

    assert round(before["B1"]["soc"], 4) == 0.5
    assert round(after["B1"]["soc"], 3) == 0.616

    assert round(before["EV1"]["soc"], 4) == 0.45
    assert round(after["EV1"]["soc"], 3) == 0.521


def test_state_from_previous_step_affects_next_step():
    api = new_api()
    initial = api.prepareStep(0)
    initial_b1_max = (
        initial["individual_flexibility"]["B1"]["p_max_kw"]
    )

    api.step(0)
    api.postStep(0)

    next_step = api.prepareStep(1)
    next_b1_max = (
        next_step["individual_flexibility"]["B1"]["p_max_kw"]
    )

    assert next_b1_max < initial_b1_max


def test_all_six_steps_match_known_final_limits():
    api = new_api()

    for step in range(6):
        api.prepareStep(step)
        api.step(step)
        api.postStep(step)

    last = api.history[-1]
    states = last["states_after"]

    assert round(states["B1"]["soc"], 3) == 0.9
    assert round(states["EV1"]["soc"], 3) == 0.57
    assert round(
        last["planned_aggregate_setpoint_kw"], 2
    ) == 25.0


def test_process_step_message_shape():
    api = new_api()
    api.prepareStep(0)
    api.step(0)
    outgoing = api.processStep(0)

    assert set(outgoing) == {"calculated", "aggregate", "dispatch"}
    calculated = outgoing["calculated"]
    assert calculated["step"] == 0
    assert round(calculated["aggregate_p_min_kw"], 2) == -57.80
    assert round(calculated["aggregate_p_max_kw"], 2) == 54.40
    assert set(calculated["individual_flexibility"]) == {
        "B1", "EV1", "PV1", "H1", "HP1"
    }
    for bounds in calculated["individual_flexibility"].values():
        assert bounds["p_min_kw"] <= bounds["p_max_kw"]
    assert outgoing["aggregate"]["step"] == 0
    assert "p_min_kw" in outgoing["aggregate"]
    assert "p_max_kw" in outgoing["aggregate"]

    dispatch = outgoing["dispatch"]
    assert dispatch["step"] == 0
    assert "individual_setpoints_kw" in dispatch
    assert set(dispatch["individual_setpoints_kw"]) == {
        "B1", "EV1", "PV1", "H1", "HP1"
    }


def run_all_tests():
    tests = [
        test_step0_aggregate_flexibility_matches_step05,
        test_step0_dispatch_matches_step05,
        test_post_step_updates_storage_state,
        test_state_from_previous_step_affects_next_step,
        test_all_six_steps_match_known_final_limits,
        test_process_step_message_shape,
    ]

    for test in tests:
        test()
        print(f"PASS: {test.__name__}")

    print(
        f"\nAll {len(tests)} STEP 06 native-adapter tests passed."
    )


if __name__ == "__main__":
    run_all_tests()
