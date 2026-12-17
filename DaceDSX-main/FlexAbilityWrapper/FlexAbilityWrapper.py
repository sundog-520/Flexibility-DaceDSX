#!/usr/bin/env python3

import configparser
import csv
import json
import logging
import os
from pathlib import Path
import sys
import time

THIS_DIR = Path(__file__).resolve().parent
DACEDSX_DIR = THIS_DIR.parent
PROJECT_ROOT = DACEDSX_DIR.parent

# Reuse DaceDSX PythonBaseWrapper exactly as existing Python wrappers do.
sys.path.append(str(DACEDSX_DIR / "PythonBaseWrapper" / "src" / "logic"))
sys.path.append(
    str(DACEDSX_DIR / "PythonBaseWrapper" / "src" / "communication")
)

# Reuse the validated STEP 01-05 FlexAbility core from project root.
sys.path.append(str(PROJECT_ROOT))

from TimeSync import TimeSync
from KafkaConsumer import KafkaConsumer
from KafkaProducer import KafkaProducer
from FlexAbilityApi import FlexAbilityAPI


config = configparser.ConfigParser()
config.read(THIS_DIR / "config.properties")

broker = config["general"]["kafkaBroker"]
registry = config["general"]["schemaRegistry"]


class FlexAbilityWrapper:
    """
    DaceDSX adapter for the STEP 01-05 FlexAbility core.

    Responsibilities of this file:
    - receive the DaceDSX scenario
    - resolve the FlexAbility configuration resource
    - join DaceDSX time synchronization
    - publish aggregate flexibility and dispatch messages
    - optionally receive an aggregate request from a DaceDSX topic

    DER physics/logic stays in the existing STEP 01-05 modules.
    """

    def __init__(self, scenarioID, instanceID):
        self.scenarioID = scenarioID
        self.instanceID = instanceID
        self.kid = scenarioID + "." + instanceID

        self.topicPre = (
            "provision.simulation."
            + scenarioID
            + ".energy."
        )
        self.timeTopic = (
            "orchestration.simulation."
            + scenarioID
            + ".sync"
        )
        self.scetopic = [
            "provision.simulation."
            + scenarioID
            + ".scenario"
        ]
        self.statusTopic = (
            "orchestration.simulation."
            + scenarioID
            + ".status"
        )
        self.restopic = [
            "provision.simulation."
            + scenarioID
            + ".resource"
        ]

        self.aggregateTopic = (
            self.topicPre + "flexibility.aggregate"
        )
        self.dispatchTopic = (
            self.topicPre + "flexibility.dispatch"
        )
        self.requestTopic = (
            self.topicPre + "flexibility.request"
        )

        self.statusProducer = KafkaProducer(
            broker,
            registry,
            self.kid + ".status",
            useAvro=False,
        )
        self.jsonProducer = KafkaProducer(
            broker,
            registry,
            self.kid + ".json",
            useAvro=False,
        )

        self.consumer = None
        self.timeSync = None
        self.sce = None
        self.sim = None
        self.parameters = {}
        self.flex_config_ref = None
        self.flex_config_path = None
        self.api = None

        self.latest_requests = {}

    def klog(self, msg):
        print(
            "klog:",
            self.statusTopic,
            self.instanceID + ": " + msg,
            flush=True,
        )
        self.statusProducer.produce(
            self.statusTopic,
            self.instanceID + ": " + msg,
        )

    def wait_for_scenario(self):
        self.klog("Waiting for scenario...")
        consumer = KafkaConsumer(
            broker,
            registry,
            self.scetopic,
            self.kid + ".sce",
        )

        while True:
            msg = consumer.poll(1.0)
            if msg is None or msg.error():
                continue

            self.sce = msg.value()

            for block in self.sce["buildingBlocks"]:
                if block["instanceID"] == self.instanceID:
                    self.sim = block
                    self.parameters = block.get(
                        "parameters", {}
                    )
                    self.klog(
                        f"Found config for {self.instanceID}"
                    )
                    break

            if self.sim is not None:
                break

        consumer.stop()

    def get_resources(self):
        for resID, resType in self.sim.get(
            "resources", {}
        ).items():
            if resType == "FlexibilityConfig":
                self.flex_config_ref = resID
                break

        if self.flex_config_ref is None:
            raise RuntimeError(
                "Scenario does not provide a "
                "FlexibilityConfig resource"
            )

        self.klog("waiting for resources")
        consumer = KafkaConsumer(
            broker,
            registry,
            self.restopic,
            self.kid + ".res",
        )

        while True:
            msg = consumer.poll(1.0)
            if msg is None:
                continue

            resource = msg.value()
            if resource is None:
                continue

            if resource.get("Type") != "FlexibilityConfig":
                continue

            file_ref = resource.get("FileReference")
            file_bytes = resource.get("File")
            resource_id = resource.get("ID")

            if (
                file_ref == self.flex_config_ref
                or resource_id
                == Path(
                    self.flex_config_ref
                ).name
            ):
                self.flex_config_path = (
                    self._materialize_resource(
                        file_ref=file_ref,
                        file_bytes=file_bytes,
                        resource_id=resource_id,
                    )
                )
                break

        consumer.stop()
        self.klog(
            f"FlexAbility config: {self.flex_config_path}"
        )

    def _materialize_resource(
        self,
        file_ref,
        file_bytes,
        resource_id,
    ):
        if file_ref:
            prefix = "file:///"
            if file_ref.startswith(prefix):
                raw = file_ref[len(prefix):]
                # DaceDSX examples use file:///../_data/...
                if raw.startswith("../"):
                    return (
                        THIS_DIR / raw
                    ).resolve()
                return Path("/" + raw).resolve()

        if file_bytes is not None:
            tmp_dir = THIS_DIR / "tmp"
            tmp_dir.mkdir(exist_ok=True)
            target = tmp_dir / (
                resource_id
                or "flexability_config.json"
            )
            with target.open("wb") as f:
                for byte in file_bytes:
                    if isinstance(byte, int):
                        f.write(
                            byte.to_bytes(
                                1, byteorder="big"
                            )
                        )
                    else:
                        f.write(bytes([byte]))
            return target

        raise RuntimeError(
            "FlexibilityConfig resource contains "
            "neither FileReference nor File"
        )

    def prepare(self):
        self.klog("started")
        self.wait_for_scenario()
        self.get_resources()
        self.klog("initialized")

        self.timeSync = TimeSync(
            broker,
            registry,
            self.timeTopic,
            self.kid + ".time",
            self.sce["execution"]["syncedParticipants"],
            logging=False,
            timeoutHandler=self.handleTimeout,
        )

        request_source = self.parameters.get(
            "request_source", "profile"
        )
        if request_source == "topic":
            self.timeSync.addExpectedTopic(
                self.requestTopic
            )

        self.timeSync.joinTiming()

        self.jsonProducer.create_topics(
            [
                self.aggregateTopic,
                self.dispatchTopic,
                self.requestTopic,
            ]
        )

        if request_source == "topic":
            self.startMainConsumer()

    def handleTimeout(self):
        if self.parameters.get(
            "request_source", "profile"
        ) == "topic":
            self.startMainConsumer()

    def startMainConsumer(self):
        if self.consumer is not None:
            self.consumer.stop()
            time.sleep(0.5)

        self.consumer = KafkaConsumer(
            broker,
            registry,
            [self.requestTopic],
            self.kid + "_request_consumer",
            avro=False,
            cb=self.processMsg,
        )
        self.consumer.listenInBG()

    def processMsg(self, inMsg):
        if inMsg is None:
            return

        raw = inMsg.value()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")

        data = json.loads(raw)
        step = int(data["step"])
        self.latest_requests[step] = float(
            data["request_kw"]
        )

        if self.timeSync is not None:
            self.timeSync.notifiyAboutReceivedMessage(
                inMsg.topic()
            )

    def startAppliedFeedbackConsumer(self):
        self.appliedTopic = (
            self.dispatchTopic.rsplit(".", 1)[0]
            + ".applied"
        )

        self.latest_applied_feedback = {}

        # Make sure the topic exists before subscribing.
        self.jsonProducer.create_topics(
            [self.appliedTopic]
        )

        self.appliedConsumer = KafkaConsumer(
            broker,
            registry,
            [self.appliedTopic],
            self.kid + ".applied",
            avro=False,
            cb=self.processAppliedFeedback,
        )

        self.appliedConsumer.listenInBG()

        print(
            "STEP07E: listening for applied feedback on "
            f"{self.appliedTopic}",
            flush=True,
        )

    def processAppliedFeedback(self, inMsg):
        if inMsg is None:
            return

        raw = inMsg.value()

        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")

        if isinstance(raw, str):
            payload = json.loads(raw)
        else:
            payload = raw

        step = int(payload["step"])

        self.latest_applied_feedback[
            step
        ] = payload

        print(
            "STEP07E: received applied feedback "
            f"step {step}: {payload}",
            flush=True,
        )

    def waitForRequest(self, step, timeout_s=30.0):
        """
        Wait for the ControllerWrapper request belonging
        to the current simulation step.
        """
        start = time.time()

        while time.time() - start < timeout_s:

            # Normally processMsg stores requests with
            # an integer step key. Accept string keys too
            # for robustness.
            if step in self.latest_requests:
                item = self.latest_requests.pop(step)

            elif str(step) in self.latest_requests:
                item = self.latest_requests.pop(str(step))

            else:
                time.sleep(0.05)
                continue

            # Support both possible storage formats:
            #   latest_requests[step] = request_kw
            # or
            #   latest_requests[step] = decoded_json
            if isinstance(item, dict):
                if "request_kw" not in item:
                    raise RuntimeError(
                        f"Request for step {step} "
                        "does not contain request_kw: "
                        f"{item}"
                    )

                request_kw = float(
                    item["request_kw"]
                )

            else:
                request_kw = float(item)

            print(
                "STEP07G REQUEST RECEIVED "
                f"step {step} | "
                f"request={request_kw:.6f} kW",
                flush=True,
            )

            return request_kw

        raise RuntimeError(
            "Timed out waiting for controller "
            f"request at step {step}"
        )


    def waitForAppliedFeedback(
        self,
        step,
        timeout_s=30,
    ):
        deadline = time.time() + timeout_s

        while time.time() < deadline:
            if step in self.latest_applied_feedback:
                return self.latest_applied_feedback.pop(
                    step
                )

            time.sleep(0.05)

        raise RuntimeError(
            "Timed out waiting for applied "
            f"feedback for step {step}"
        )

    def _publish_json(self, topic, payload):
        self.jsonProducer.produce(
            topic,
            json.dumps(payload),
            timestamp=self.timeSync.currentLocalTime,
        )
        self.timeSync.notifiyAboutSentMessage(topic)

    def _build_dynamic_result_row(
        self,
        step,
        outgoing,
        feedback,
        post_record,
    ):
        planned = outgoing["dispatch"][
            "individual_setpoints_kw"
        ]
        applied = feedback[
            "applied_setpoints_kw"
        ]
        states = post_record["states_after"]
        grid = feedback.get("grid") or {}

        calculated = outgoing["calculated"]
        communicated = outgoing["aggregate"]
        individual_flex = calculated[
            "individual_flexibility"
        ]

        b1 = states["B1"]
        ev1 = states["EV1"]
        pv1 = states["PV1"]
        h1 = states["H1"]
        hp1 = states["HP1"]

        planned_agg = float(
            outgoing["dispatch"]["setpoint_kw"]
        )
        applied_agg = float(
            post_record["aggregate_setpoint_kw"]
        )

        request_kw = float(
            outgoing["dispatch"]["request_kw"]
        )

        calculated_p_min_kw = float(
            calculated["aggregate_p_min_kw"]
        )
        calculated_p_max_kw = float(
            calculated["aggregate_p_max_kw"]
        )

        communicated_p_min_kw = float(
            communicated["p_min_kw"]
        )
        communicated_p_max_kw = float(
            communicated["p_max_kw"]
        )

        return {
            "step": int(step),

            # ---------------------------------
            # Flexibility information tracking
            # ---------------------------------

            "calculated_p_min_kw":
                calculated_p_min_kw,
            "calculated_p_max_kw":
                calculated_p_max_kw,

            "communicated_p_min_kw":
                communicated_p_min_kw,
            "communicated_p_max_kw":
                communicated_p_max_kw,

            "communicated_minus_calculated_p_min_kw":
                communicated_p_min_kw
                - calculated_p_min_kw,

            "communicated_minus_calculated_p_max_kw":
                communicated_p_max_kw
                - calculated_p_max_kw,

            # Legacy aliases kept for compatibility.
            "aggregate_p_min_kw":
                communicated_p_min_kw,
            "aggregate_p_max_kw":
                communicated_p_max_kw,

            # ---------------------------------
            # Request / planned / delivered
            # ---------------------------------

            "request_kw": request_kw,
            "planned_aggregate_kw": planned_agg,

            "delivered_aggregate_kw": applied_agg,

            # Legacy alias.
            "applied_aggregate_kw": applied_agg,

            "request_minus_planned_kw":
                request_kw - planned_agg,

            "planned_minus_delivered_kw":
                planned_agg - applied_agg,

            # Legacy error definition:
            # applied - planned
            "planned_applied_error_kw":
                applied_agg - planned_agg,

            "clipped": bool(
                outgoing["dispatch"]["clipped"]
            ),

            # ---------------------------------
            # Calculated flexibility per DER
            # ---------------------------------

            "calculated_B1_p_min_kw": float(
                individual_flex["B1"]["p_min_kw"]
            ),
            "calculated_B1_p_max_kw": float(
                individual_flex["B1"]["p_max_kw"]
            ),

            "calculated_EV1_p_min_kw": float(
                individual_flex["EV1"]["p_min_kw"]
            ),
            "calculated_EV1_p_max_kw": float(
                individual_flex["EV1"]["p_max_kw"]
            ),

            "calculated_PV1_p_min_kw": float(
                individual_flex["PV1"]["p_min_kw"]
            ),
            "calculated_PV1_p_max_kw": float(
                individual_flex["PV1"]["p_max_kw"]
            ),

            "calculated_H1_p_min_kw": float(
                individual_flex["H1"]["p_min_kw"]
            ),
            "calculated_H1_p_max_kw": float(
                individual_flex["H1"]["p_max_kw"]
            ),

            "calculated_HP1_p_min_kw": float(
                individual_flex["HP1"]["p_min_kw"]
            ),
            "calculated_HP1_p_max_kw": float(
                individual_flex["HP1"]["p_max_kw"]
            ),

            "planned_B1_kw": float(planned["B1"]),
            "planned_EV1_kw": float(planned["EV1"]),
            "planned_PV1_kw": float(planned["PV1"]),
            "planned_H1_kw": float(planned["H1"]),
            "planned_HP1_kw": float(planned["HP1"]),

            "applied_B1_kw": float(applied["B1"]),
            "applied_EV1_kw": float(applied["EV1"]),
            "applied_PV1_kw": float(applied["PV1"]),
            "applied_H1_kw": float(applied["H1"]),
            "applied_HP1_kw": float(applied["HP1"]),

            "B1_soc": float(b1["soc"]),
            "B1_energy_kwh": float(
                b1["energy_kwh"]
            ),
            "B1_available": bool(
                b1["available"]
            ),

            "EV1_soc": float(ev1["soc"]),
            "EV1_energy_kwh": float(
                ev1["energy_kwh"]
            ),
            "EV1_available": bool(
                ev1["available"]
            ),
            "EV1_v2g_enabled": bool(
                ev1["v2g_enabled"]
            ),

            "PV1_available": bool(
                pv1["available"]
            ),
            "PV1_available_generation_kw": float(
                pv1["available_generation_kw"]
            ),
            "PV1_baseline_kw": float(
                pv1["baseline_power_kw"]
            ),
            "PV1_current_kw": float(
                pv1["current_power_kw"]
            ),

            "H1_available": bool(
                h1["available"]
            ),
            "H1_baseline_kw": float(
                h1["baseline_power_kw"]
            ),
            "H1_current_kw": float(
                h1["current_power_kw"]
            ),

            "HP1_available": bool(
                hp1["available"]
            ),
            "HP1_baseline_kw": float(
                hp1["baseline_power_kw"]
            ),
            "HP1_current_kw": float(
                hp1["current_power_kw"]
            ),

            "bus1_voltage_pu":
                grid.get("bus1_voltage_pu"),
            "bus2_voltage_pu":
                grid.get("bus2_voltage_pu"),
            "voltage_min_pu":
                grid.get("voltage_min_pu"),
            "voltage_max_pu":
                grid.get("voltage_max_pu"),
            "line1_loading_percent":
                grid.get("line1_loading_percent"),
            "trafo_loading_percent":
                grid.get("trafo_loading_percent"),
            "grid_import_kw":
                grid.get("grid_import_kw"),

            "powerflow_converged": bool(
                feedback.get(
                    "powerflow_converged",
                    False,
                )
            ),
        }

    def _write_dynamic_results(self, rows):
        if not rows:
            return

        result_dir = (
            DACEDSX_DIR
            / "_data"
            / "results"
            / self.scenarioID
        )
        result_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        csv_path = (
            result_dir / "dynamic_results.csv"
        )

        with csv_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as f:
            writer = csv.DictWriter(
                f,
                fieldnames=list(rows[0].keys()),
            )
            writer.writeheader()
            writer.writerows(rows)

        def values(name):
            return [
                float(r[name])
                for r in rows
                if r.get(name) is not None
            ]

        voltage_min = values(
            "voltage_min_pu"
        )
        voltage_max = values(
            "voltage_max_pu"
        )
        line_loading = values(
            "line1_loading_percent"
        )
        trafo_loading = values(
            "trafo_loading_percent"
        )
        grid_import = values(
            "grid_import_kw"
        )
        dispatch_error = values(
            "planned_applied_error_kw"
        )

        clipped_steps = [
            int(r["step"])
            for r in rows
            if r["clipped"]
        ]

        converged = all(
            r["powerflow_converged"]
            for r in rows
        )

        summary_path = (
            result_dir / "summary.txt"
        )

        with summary_path.open(
            "w",
            encoding="utf-8",
        ) as f:
            f.write(
                f"scenario: {self.scenarioID}\n"
            )
            f.write(
                f"recorded_steps: {len(rows)}\n"
            )
            f.write(
                "powerflow_all_converged: "
                f"{converged}\n"
            )
            f.write(
                "clipped_steps: "
                f"{clipped_steps}\n"
            )

            f.write(
                "B1_SOC_start: "
                f"{rows[0]['B1_soc']:.6f}\n"
            )
            f.write(
                "B1_SOC_end: "
                f"{rows[-1]['B1_soc']:.6f}\n"
            )
            f.write(
                "EV1_SOC_start: "
                f"{rows[0]['EV1_soc']:.6f}\n"
            )
            f.write(
                "EV1_SOC_end: "
                f"{rows[-1]['EV1_soc']:.6f}\n"
            )

            if voltage_min:
                f.write(
                    "voltage_min_pu: "
                    f"{min(voltage_min):.6f}\n"
                )

            if voltage_max:
                f.write(
                    "voltage_max_pu: "
                    f"{max(voltage_max):.6f}\n"
                )

            if line_loading:
                f.write(
                    "line_loading_max_percent: "
                    f"{max(line_loading):.6f}\n"
                )

            if trafo_loading:
                f.write(
                    "trafo_loading_max_percent: "
                    f"{max(trafo_loading):.6f}\n"
                )

            if grid_import:
                f.write(
                    "grid_import_min_kw: "
                    f"{min(grid_import):.6f}\n"
                )
                f.write(
                    "grid_import_max_kw: "
                    f"{max(grid_import):.6f}\n"
                )

            if dispatch_error:
                f.write(
                    "max_abs_planned_applied_error_kw: "
                    f"{max(abs(v) for v in dispatch_error):.9f}\n"
                )

    def run(self):
        self.klog("simulating")

        stepLengthMs = int(self.sim["stepLength"])
        sim_end = int(self.sce["simulationEnd"])
        request_source = self.parameters.get(
            "request_source", "profile"
        )

        self.api = FlexAbilityAPI(
            config_path=self.flex_config_path,
            step_length_ms=stepLengthMs,
            scenario_id=self.scenarioID,
            instance_id=self.instanceID,
        )
        self.api.init()

        use_applied_feedback = (
            str(
                self.parameters.get(
                    "applied_feedback_source",
                    "planned",
                )
            ).lower()
            == "topic"
        )

        self.appliedConsumer = None

        if use_applied_feedback:
            self.startAppliedFeedbackConsumer()

        iteration = 0
        dynamic_rows = []

        # STEP10A:
        # Stores the previous timestep's calculated
        # aggregate flexibility for communication-delay
        # experiments.
        previous_calculated_aggregate = None

        # STEP10B:
        # Last aggregate successfully available to
        # the controller. Used as zero-order hold
        # during packet-loss steps.
        last_successful_aggregate = None

        try:
            while self.timeSync.currentLocalTime < sim_end:
                self.timeSync.timeAdvance(
                    stepLengthMs
                )

                self.api.prepareStep(iteration)

                if request_source == "topic":
                    prepared_aggregate = (
                        self.api.getPreparedAggregate(
                            iteration
                        )
                    )

                    communication_mode = str(
                        self.parameters.get(
                            "communication_mode",
                            "none",
                        )
                    ).strip().lower()

                    # Packet-loss steps are passed through
                    # the Avro scenario parameters as a
                    # comma-separated string, e.g. "2,3".
                    raw_packet_loss_steps = (
                        self.parameters.get(
                            "packet_loss_steps",
                            "",
                        )
                    )

                    if isinstance(
                        raw_packet_loss_steps,
                        str,
                    ):
                        packet_loss_steps = [
                            int(x.strip())
                            for x in
                            raw_packet_loss_steps.replace(
                                ";",
                                ",",
                            ).split(",")
                            if x.strip()
                        ]
                    else:
                        packet_loss_steps = [
                            int(x)
                            for x in
                            raw_packet_loss_steps
                        ]

                    # ------------------------------------------------
                    # STEP10A: one-step communication delay
                    # ------------------------------------------------
                    if (
                        communication_mode
                        == "one_step_delay"
                        and iteration > 0
                        and previous_calculated_aggregate
                        is not None
                    ):
                        communicated_aggregate = dict(
                            previous_calculated_aggregate
                        )

                        communicated_aggregate[
                            "step"
                        ] = iteration

                        print(
                            "STEP10A COMM DELAY "
                            f"step {iteration} | "
                            f"CALC=["
                            f"{prepared_aggregate['p_min_kw']:.6f}, "
                            f"{prepared_aggregate['p_max_kw']:.6f}] kW | "
                            f"COMM(previous)=["
                            f"{communicated_aggregate['p_min_kw']:.6f}, "
                            f"{communicated_aggregate['p_max_kw']:.6f}] kW",
                            flush=True,
                        )

                    # ------------------------------------------------
                    # STEP10B: packet loss + last-value hold
                    # ------------------------------------------------
                    elif (
                        communication_mode
                        == "packet_loss"
                        and iteration
                        in packet_loss_steps
                        and last_successful_aggregate
                        is not None
                    ):
                        communicated_aggregate = dict(
                            last_successful_aggregate
                        )

                        communicated_aggregate[
                            "step"
                        ] = iteration

                        print(
                            "STEP10B PACKET LOSS "
                            f"step {iteration} | "
                            "current aggregate lost | "
                            f"CALC=["
                            f"{prepared_aggregate['p_min_kw']:.6f}, "
                            f"{prepared_aggregate['p_max_kw']:.6f}] kW | "
                            f"COMM(last-known)=["
                            f"{communicated_aggregate['p_min_kw']:.6f}, "
                            f"{communicated_aggregate['p_max_kw']:.6f}] kW",
                            flush=True,
                        )

                    else:
                        communicated_aggregate = dict(
                            prepared_aggregate
                        )

                        if (
                            communication_mode
                            == "one_step_delay"
                        ):
                            print(
                                "STEP10A COMM DELAY "
                                "step 0 | "
                                "no previous aggregate; "
                                "using current CALC",
                                flush=True,
                            )

                        if (
                            communication_mode
                            == "packet_loss"
                        ):
                            # Current packet arrived
                            # successfully.
                            last_successful_aggregate = dict(
                                prepared_aggregate
                            )

                            print(
                                "STEP10B PACKET RECEIVED "
                                f"step {iteration} | "
                                f"COMM=current CALC",
                                flush=True,
                            )

                    # Save CALC(t) for STEP10A delay.
                    previous_calculated_aggregate = dict(
                        prepared_aggregate
                    )

                    self._publish_json(
                        self.aggregateTopic,
                        communicated_aggregate,
                    )

                    print(
                        "STEP07G AGGREGATE "
                        f"step {iteration} | "
                        f"[{communicated_aggregate['p_min_kw']:.6f}, "
                        f"{communicated_aggregate['p_max_kw']:.6f}] kW",
                        flush=True,
                    )

                    request_kw = self.waitForRequest(
                        iteration
                    )

                    print(
                        "STEP07G REQUEST RECEIVED "
                        f"step {iteration} | "
                        f"{request_kw:.6f} kW",
                        flush=True,
                    )

                else:
                    request_kw = None

                self.api.step(
                    iteration,
                    request_kw=request_kw,
                )

                outgoing = self.api.processStep(
                    iteration
                )

                # STEP10A:
                # In topic/controller mode the aggregate
                # stored in the result must represent what
                # was actually COMMUNICATED to the
                # controller, not the current CALC value.
                #
                # outgoing["calculated"] remains unchanged.
                if request_source == "topic":
                    outgoing["aggregate"] = dict(
                        communicated_aggregate
                    )

                # In profile mode aggregate is still
                # published here. In controller/topic
                # mode it was already published before
                # waiting for the controller.
                if request_source != "topic":
                    self._publish_json(
                        self.aggregateTopic,
                        outgoing["aggregate"],
                    )

                self._publish_json(
                    self.dispatchTopic,
                    outgoing["dispatch"],
                )

                if use_applied_feedback:
                    feedback = (
                        self.waitForAppliedFeedback(
                            iteration
                        )
                    )

                    if not feedback.get(
                        "powerflow_converged",
                        False,
                    ):
                        raise RuntimeError(
                            "Pandapower did not converge "
                            f"for step {iteration}"
                        )

                    applied_setpoints_kw = (
                        feedback[
                            "applied_setpoints_kw"
                        ]
                    )

                    post_record = self.api.postStep(
                        iteration,
                        applied_setpoints_kw=
                            applied_setpoints_kw,
                    )

                    print(
                        "STEP07E: FlexAbility state "
                        f"updated from applied feedback "
                        f"step {iteration} | "
                        f"aggregate applied="
                        f"{post_record['aggregate_setpoint_kw']:.6f} kW",
                        flush=True,
                    )

                    result_row = (
                        self._build_dynamic_result_row(
                            iteration,
                            outgoing,
                            feedback,
                            post_record,
                        )
                    )

                    dynamic_rows.append(
                        result_row
                    )

                    self._write_dynamic_results(
                        dynamic_rows
                    )

                    print(
                        "STEP07F RESULT "
                        f"step {iteration}: recorded",
                        flush=True,
                    )

                    calculated = outgoing["calculated"]
                    communicated = outgoing["aggregate"]
                    planned = outgoing["dispatch"]

                    delivered_aggregate_kw = float(
                        sum(
                            feedback[
                                "applied_setpoints_kw"
                            ].values()
                        )
                    )

                    calc_comm_min_error_kw = (
                        float(
                            communicated["p_min_kw"]
                        )
                        - float(
                            calculated[
                                "aggregate_p_min_kw"
                            ]
                        )
                    )

                    calc_comm_max_error_kw = (
                        float(
                            communicated["p_max_kw"]
                        )
                        - float(
                            calculated[
                                "aggregate_p_max_kw"
                            ]
                        )
                    )

                    planned_delivery_error_kw = (
                        float(
                            planned["setpoint_kw"]
                        )
                        - delivered_aggregate_kw
                    )

                    print(
                        "STEP07F TRACK "
                        f"step {iteration} | "
                        f"CALC=["
                        f"{calculated['aggregate_p_min_kw']:.6f}, "
                        f"{calculated['aggregate_p_max_kw']:.6f}] kW | "
                        f"COMM=["
                        f"{communicated['p_min_kw']:.6f}, "
                        f"{communicated['p_max_kw']:.6f}] kW | "
                        f"REQ={planned['request_kw']:.6f} kW | "
                        f"PLAN={planned['setpoint_kw']:.6f} kW | "
                        f"DELIV={delivered_aggregate_kw:.6f} kW | "
                        f"Ecomm=["
                        f"{calc_comm_min_error_kw:.6f}, "
                        f"{calc_comm_max_error_kw:.6f}] kW | "
                        f"Edelivery="
                        f"{planned_delivery_error_kw:.6f} kW",
                        flush=True,
                    )

                    individual_parts = []

                    for der_id, flex in calculated[
                        "individual_flexibility"
                    ].items():
                        individual_parts.append(
                            f"{der_id}=["
                            f"{flex['p_min_kw']:.6f},"
                            f"{flex['p_max_kw']:.6f}]"
                        )

                    print(
                        "STEP07F INDIVIDUAL "
                        f"step {iteration} | "
                        + " | ".join(individual_parts),
                        flush=True,
                    )

                else:
                    # STEP06/native smoke mode:
                    # planned dispatch is treated as applied.
                    self.api.postStep(iteration)

                iteration += 1

            self.klog("finished")

        finally:
            if self.api is not None:
                self.api.destroy()
            if self.consumer is not None:
                self.consumer.stop()
            if self.appliedConsumer is not None:
                self.appliedConsumer.stop()
            if self.timeSync is not None:
                self.timeSync.leaveTiming()


def main():
    if len(sys.argv) > 2:
        scenarioID, instanceID = (
            sys.argv[1],
            sys.argv[2],
        )
    else:
        print(
            "Usage: python3 FlexAbilityWrapper.py "
            "<scenarioID> <instanceID>"
        )
        sys.exit(1)

    wrapper = FlexAbilityWrapper(
        scenarioID,
        instanceID,
    )
    wrapper.prepare()
    wrapper.run()


if __name__ == "__main__":
    main()
