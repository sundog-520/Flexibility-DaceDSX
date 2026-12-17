#!/usr/bin/env python3

import configparser
import json
from pathlib import Path
import sys
import time


THIS_DIR = Path(__file__).resolve().parent
DACEDSX_DIR = THIS_DIR.parent

sys.path.append(
    str(
        DACEDSX_DIR
        / "PythonBaseWrapper"
        / "src"
        / "logic"
    )
)
sys.path.append(
    str(
        DACEDSX_DIR
        / "PythonBaseWrapper"
        / "src"
        / "communication"
    )
)

from TimeSync import TimeSync
from KafkaConsumer import KafkaConsumer
from KafkaProducer import KafkaProducer


config = configparser.ConfigParser()
config.read(THIS_DIR / "config.properties")

broker = config["general"]["kafkaBroker"]
registry = config["general"]["schemaRegistry"]


class ControllerWrapper:

    DEFAULT_REQUEST_PROFILE_KW = [
        20.0,
        -25.0,
        30.0,
        -15.0,
        25.0,
        40.0,
    ]

    def __init__(self, scenarioID, instanceID):
        self.scenarioID = scenarioID
        self.instanceID = instanceID
        self.kid = scenarioID + "." + instanceID

        self.topicPre = (
            "provision.simulation."
            + scenarioID
            + ".energy."
        )

        self.aggregateTopic = (
            self.topicPre
            + "flexibility.aggregate"
        )

        self.requestTopic = (
            self.topicPre
            + "flexibility.request"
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

        self.sce = None
        self.sim = None
        self.parameters = {}
        self.timeSync = None

        self.consumer = None
        self.latest_aggregates = {}

        self.controller_mode = "profile"

        self.request_profile_kw = list(
            self.DEFAULT_REQUEST_PROFILE_KW
        )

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
                if (
                    block["instanceID"]
                    == self.instanceID
                ):
                    self.sim = block
                    self.parameters = block.get(
                        "parameters",
                        {},
                    )

                    self.klog(
                        "Found config for "
                        + self.instanceID
                    )
                    break

            if self.sim is not None:
                break

        consumer.stop()

    def _load_parameters(self):
        self.controller_mode = str(
            self.parameters.get(
                "controller_mode",
                "profile",
            )
        ).lower()

        if self.controller_mode not in (
            "profile",
            "midpoint",
            "grid_min_import",
            "peak_shaving",
        ):
            raise ValueError(
                "Unsupported controller_mode: "
                + self.controller_mode
            )

        print(
            "STEP07G CONTROLLER MODE: "
            + self.controller_mode,
            flush=True,
        )

    def prepare(self):
        self.klog("started")

        self.wait_for_scenario()
        self._load_parameters()

        self.klog("initialized")

        self.jsonProducer.create_topics(
            [
                self.aggregateTopic,
                self.requestTopic,
            ]
        )

        if self.controller_mode == "profile":
            # STEP07G-1 compatibility:
            # profile controller remains a synchronized
            # participant.
            self.timeSync = TimeSync(
                broker,
                registry,
                self.timeTopic,
                self.kid + ".time",
                self.sce["execution"][
                    "syncedParticipants"
                ],
                logging=False,
                timeoutHandler=None,
            )

            self.timeSync.joinTiming()

        else:
            # STEP07G-2:
            # reactive controller is event-driven.
            #
            # FlexAbility and Pandapower remain the
            # synchronized physical simulators.
            # Controller reacts inside the timestep
            # to aggregate flexibility messages.
            self.timeSync = None

            self.startAggregateConsumer()

            print(
                "STEP07G EVENT-DRIVEN CONTROLLER READY",
                flush=True,
            )

        time.sleep(1.0)

    def startAggregateConsumer(self):
        if self.consumer is not None:
            self.consumer.stop()
            time.sleep(0.5)

        self.consumer = KafkaConsumer(
            broker,
            registry,
            [self.aggregateTopic],
            self.kid + "_aggregate_consumer",
            avro=False,
            cb=self.processAggregate,
        )

        self.consumer.listenInBG()

        print(
            "STEP07G: listening for aggregate on "
            + self.aggregateTopic,
            flush=True,
        )

    def processAggregate(self, inMsg):
        if inMsg is None:
            return

        raw = inMsg.value()

        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")

        if isinstance(raw, str):
            data = json.loads(raw)
        else:
            data = raw

        step = int(data["step"])

        self.latest_aggregates[step] = {
            "step": step,
            "p_min_kw": float(
                data["p_min_kw"]
            ),
            "p_max_kw": float(
                data["p_max_kw"]
            ),
        }

        if self.timeSync is not None:
            self.timeSync.notifiyAboutReceivedMessage(
                inMsg.topic()
            )

    def waitForAggregate(
        self,
        step,
        timeout_s=30,
    ):
        deadline = time.time() + timeout_s

        while time.time() < deadline:
            if step in self.latest_aggregates:
                return self.latest_aggregates.pop(
                    step
                )

            time.sleep(0.05)

        raise RuntimeError(
            "Timed out waiting for aggregate "
            f"flexibility for step {step}"
        )

    def calculate_midpoint_request(
        self,
        aggregate,
    ):
        p_min = float(
            aggregate["p_min_kw"]
        )
        p_max = float(
            aggregate["p_max_kw"]
        )

        return p_min + 0.5 * (
            p_max - p_min
        )

    def calculate_grid_min_import_request(
        self,
        aggregate,
    ):
        """
        STEP08B:
        Choose the minimum feasible aggregate power.

        Project sign convention:
            positive = consumption / grid import
            negative = injection / discharge

        Therefore p_min represents the operating point
        that minimizes DER-side net consumption.
        """
        p_min = float(
            aggregate["p_min_kw"]
        )

        return p_min


    def calculate_peak_shaving_request(
        self,
        step,
        aggregate,
    ):
        """
        STEP08B-2:
        Feed-forward peak-shaving controller.

        Target grid import:
            60 kW

        The background-equivalent import profile was
        derived from the STEP08A No-Flex baseline:

            background_equivalent
            = baseline_grid_import
              - baseline_DER_aggregate

        The desired aggregate DER power is:

            P_DER_target
            = P_grid_target
              - P_background_equivalent

        Finally, the request is clipped to the
        currently feasible aggregate interval.
        """

        target_grid_import_kw = 60.0

        background_grid_import_kw = [
            71.965716,
            81.878789,
            91.854542,
            79.857030,
            58.829490,
            56.950076,
        ]

        if step >= len(
            background_grid_import_kw
        ):
            raise RuntimeError(
                "No peak-shaving reference "
                f"available for step {step}"
            )

        p_min = float(
            aggregate["p_min_kw"]
        )

        p_max = float(
            aggregate["p_max_kw"]
        )

        desired_kw = (
            target_grid_import_kw
            - background_grid_import_kw[step]
        )

        request_kw = min(
            max(desired_kw, p_min),
            p_max,
        )

        print(
            "STEP08B PEAK SHAVING "
            f"step {step} | "
            f"target_grid={target_grid_import_kw:.6f} kW | "
            f"desired_DER={desired_kw:.6f} kW | "
            f"feasible=[{p_min:.6f}, {p_max:.6f}] kW | "
            f"request={request_kw:.6f} kW",
            flush=True,
        )

        return request_kw


    def publish_request(
        self,
        step,
        request_kw,
    ):
        payload = {
            "step": int(step),
            "request_kw": float(
                request_kw
            ),
        }

        if self.timeSync is not None:
            self.jsonProducer.produce(
                self.requestTopic,
                json.dumps(payload),
                timestamp=(
                    self.timeSync.currentLocalTime
                ),
            )

            self.timeSync.notifiyAboutSentMessage(
                self.requestTopic
            )

        else:
            self.jsonProducer.produce(
                self.requestTopic,
                json.dumps(payload),
            )

        print(
            "STEP07G REQUEST "
            f"step {step} | "
            f"request={request_kw:.6f} kW",
            flush=True,
        )

    def run(self):
        self.klog("simulating")

        stepLengthMs = int(
            self.sim["stepLength"]
        )

        sim_end = int(
            self.sce["simulationEnd"]
        )

        n_steps = max(
            1,
            sim_end // stepLengthMs,
        )

        try:
            if self.controller_mode == "profile":
                iteration = 0

                while (
                    self.timeSync.currentLocalTime
                    < sim_end
                ):
                    if (
                        iteration
                        >= len(
                            self.request_profile_kw
                        )
                    ):
                        raise RuntimeError(
                            "No profile request for "
                            f"step {iteration}"
                        )

                    request_kw = (
                        self.request_profile_kw[
                            iteration
                        ]
                    )

                    self.publish_request(
                        iteration,
                        request_kw,
                    )

                    self.timeSync.timeAdvance(
                        stepLengthMs
                    )

                    iteration += 1

            else:
                # STEP07G-2 event-driven controller.
                #
                # No timeAdvance() here.
                # Each aggregate message defines the
                # controller action for that timestep.

                for iteration in range(
                    n_steps
                ):
                    aggregate = (
                        self.waitForAggregate(
                            iteration
                        )
                    )

                    print(
                        "STEP07G AGGREGATE RECEIVED "
                        f"step {iteration} | "
                        f"[{aggregate['p_min_kw']:.6f}, "
                        f"{aggregate['p_max_kw']:.6f}] kW",
                        flush=True,
                    )

                    if self.controller_mode == "midpoint":
                        request_kw = (
                            self.calculate_midpoint_request(
                                aggregate
                            )
                        )

                    elif self.controller_mode == "grid_min_import":
                        request_kw = (
                            self.calculate_grid_min_import_request(
                                aggregate
                            )
                        )

                    elif self.controller_mode == "peak_shaving":
                        request_kw = (
                            self.calculate_peak_shaving_request(
                                iteration,
                                aggregate,
                            )
                        )

                    else:
                        raise RuntimeError(
                            "Unsupported event-driven "
                            "controller mode: "
                            f"{self.controller_mode}"
                        )

                    self.publish_request(
                        iteration,
                        request_kw,
                    )

            self.klog("finished")

        finally:
            if self.consumer is not None:
                self.consumer.stop()

            if self.timeSync is not None:
                self.timeSync.leaveTiming()


def main():
    if len(sys.argv) > 2:
        scenarioID = sys.argv[1]
        instanceID = sys.argv[2]
    else:
        print(
            "Usage: python3 ControllerWrapper.py "
            "<scenarioID> <instanceID>"
        )
        sys.exit(1)

    wrapper = ControllerWrapper(
        scenarioID,
        instanceID,
    )

    wrapper.prepare()
    wrapper.run()


if __name__ == "__main__":
    main()
