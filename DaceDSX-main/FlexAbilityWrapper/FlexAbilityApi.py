from __future__ import annotations

import json
from pathlib import Path

from all_der_fleet import AllDERFleet


class FlexAbilityAPI:
    """
    Thin API bridge between the DaceDSX wrapper lifecycle and the
    already validated STEP 01-05 FlexAbility core.

    The core models are NOT reimplemented here. This class only maps
    DaceDSX-style lifecycle calls to AllDERFleet.
    """

    def __init__(
        self,
        config_path,
        step_length_ms=1000,
        scenario_id="",
        instance_id="FlexAbilityWrapper0",
    ):
        self.config_path = Path(config_path)
        self.step_length_ms = int(step_length_ms)
        self.scenario_id = scenario_id
        self.instance_id = instance_id

        self.config = None
        self.fleet = None
        self.horizon_h = None
        self.dt_h = None
        self.request_profile_kw = []

        self.current_prepared = None
        self.current_dispatch = None
        self.current_step = None
        self.history = []

    def init(self):
        if not self.config_path.exists():
            raise FileNotFoundError(
                f"FlexAbility config not found: {self.config_path}"
            )

        self.config = json.loads(
            self.config_path.read_text(encoding="utf-8")
        )

        self.fleet = AllDERFleet(self.config["resources"])

        sim_cfg = self.config["simulation"]
        self.horizon_h = float(
            sim_cfg["flexibility_horizon_h"]
        )
        self.dt_h = float(sim_cfg["time_step_h"])
        self.request_profile_kw = [
            float(v)
            for v in sim_cfg.get("aggregate_requests_kw", [])
        ]

        if self.horizon_h <= 0:
            raise ValueError(
                "flexibility_horizon_h must be > 0"
            )
        if self.dt_h <= 0:
            raise ValueError("time_step_h must be > 0")
        if self.dt_h > self.horizon_h:
            raise ValueError(
                "time_step_h must not exceed "
                "flexibility_horizon_h"
            )

        return self.get_metadata()

    def get_metadata(self):
        return {
            "scenario_id": self.scenario_id,
            "instance_id": self.instance_id,
            "step_length_ms": self.step_length_ms,
            "horizon_h": self.horizon_h,
            "dt_h": self.dt_h,
        }

    def prepareStep(self, step):
        """
        Calculate current states and feasible flexibility BEFORE dispatch.
        """
        self._require_initialized()
        self.current_step = int(step)

        states_before = self.fleet.get_states(self.current_step)
        individual = self.fleet.get_individual_flexibility(
            horizon_h=self.horizon_h,
            step=self.current_step,
        )
        p_min_agg, p_max_agg = self.fleet.aggregator.aggregate(
            individual
        )

        self.current_prepared = {
            "step": self.current_step,
            "aggregate_p_min_kw": float(p_min_agg),
            "aggregate_p_max_kw": float(p_max_agg),
            "individual_flexibility": individual,
            "states_before": states_before,
        }
        return self.current_prepared

    def getPreparedAggregate(self, step):
        """
        Return the aggregate flexibility calculated by
        prepareStep(), before any controller request or
        disaggregation is performed.
        """
        self._require_initialized()

        step = int(step)

        if (
            self.current_prepared is None
            or int(
                self.current_prepared["step"]
            ) != step
        ):
            raise RuntimeError(
                "prepareStep() must be called "
                "before getPreparedAggregate() "
                f"for step {step}"
            )

        return {
            "step": step,
            "p_min_kw": float(
                self.current_prepared[
                    "aggregate_p_min_kw"
                ]
            ),
            "p_max_kw": float(
                self.current_prepared[
                    "aggregate_p_max_kw"
                ]
            ),
        }

    def get_profile_request(self, step):
        step = int(step)
        if step < 0 or step >= len(self.request_profile_kw):
            raise IndexError(
                f"No aggregate request profile value for step {step}"
            )
        return self.request_profile_kw[step]

    def step(self, step, request_kw=None):
        """
        Run aggregation/disaggregation for one step.

        request_kw may come from:
        - the existing STEP 05 request profile (smoke/integration test), or
        - a DaceDSX topic later in the full co-simulation.
        """
        self._require_initialized()

        step = int(step)
        if self.current_prepared is None or (
            self.current_prepared["step"] != step
        ):
            self.prepareStep(step)

        if request_kw is None:
            request_kw = self.get_profile_request(step)

        self.current_dispatch = (
            self.fleet.dispatch_aggregate_request(
                request_kw=float(request_kw),
                horizon_h=self.horizon_h,
                step=step,
            )
        )

        return {
            "step": step,
            **self.current_dispatch,
        }

    def processStep(self, step):
        """
        Return the values that the wrapper should publish.

        Keeping this method separate mirrors the existing DaceDSX
        pandapower/PyPSA API lifecycle.
        """
        if self.current_dispatch is None:
            raise RuntimeError(
                "step() must be called before processStep()"
            )

        if int(step) != int(self.current_step):
            raise ValueError("processStep called for wrong step")

        calculated_individual = {
            der_id: {
                "p_min_kw": float(values["p_min_kw"]),
                "p_max_kw": float(values["p_max_kw"]),
            }
            for der_id, values in self.current_prepared[
                "individual_flexibility"
            ].items()
        }

        return {
            "calculated": {
                "step": int(step),
                "aggregate_p_min_kw": float(
                    self.current_prepared[
                        "aggregate_p_min_kw"
                    ]
                ),
                "aggregate_p_max_kw": float(
                    self.current_prepared[
                        "aggregate_p_max_kw"
                    ]
                ),
                "individual_flexibility":
                    calculated_individual,
            },
            "aggregate": {
                "step": int(step),
                "p_min_kw": float(
                    self.current_dispatch[
                        "aggregate_p_min_kw"
                    ]
                ),
                "p_max_kw": float(
                    self.current_dispatch[
                        "aggregate_p_max_kw"
                    ]
                ),
            },
            "dispatch": {
                "step": int(step),
                "request_kw": float(
                    self.current_dispatch[
                        "aggregate_request_kw"
                    ]
                ),
                "setpoint_kw": float(
                    self.current_dispatch[
                        "aggregate_setpoint_kw"
                    ]
                ),
                "clipped": bool(
                    self.current_dispatch["clipped"]
                ),
                "individual_setpoints_kw": {
                    k: float(v)
                    for k, v in self.current_dispatch[
                        "individual_setpoints"
                    ].items()
                },
            },
        }

    def postStep(self, step, applied_setpoints_kw=None):
        """
        Update DER internal states.

        For the STEP 06 smoke scenario, applied_setpoints_kw is omitted
        and the planned dispatch is applied directly.

        In the later grid-coupled scenario, the pandapower participant can
        return the ACTUALLY applied setpoints here. This is what enables
        communication-delay/loss experiments without SOC drift.
        """
        self._require_initialized()

        step = int(step)
        if self.current_dispatch is None:
            raise RuntimeError(
                "step() must be called before postStep()"
            )

        if applied_setpoints_kw is None:
            applied_setpoints_kw = (
                self.current_dispatch[
                    "individual_setpoints"
                ]
            )

        applied_setpoints_kw = {
            k: float(v)
            for k, v in applied_setpoints_kw.items()
        }

        self.fleet.apply_dispatch(
            individual_setpoints=applied_setpoints_kw,
            dt_h=self.dt_h,
            step=step,
        )

        states_after = self.fleet.get_states(step)

        record = {
            "step": step,
            "aggregate_request_kw": float(
                self.current_dispatch[
                    "aggregate_request_kw"
                ]
            ),
            "aggregate_setpoint_kw": float(
                sum(applied_setpoints_kw.values())
            ),
            "planned_aggregate_setpoint_kw": float(
                self.current_dispatch[
                    "aggregate_setpoint_kw"
                ]
            ),
            "applied_setpoints_kw": applied_setpoints_kw,
            "states_after": states_after,
        }
        self.history.append(record)
        return record

    def destroy(self):
        return None

    def _require_initialized(self):
        if self.fleet is None:
            raise RuntimeError(
                "FlexAbilityAPI.init() must be called first"
            )
