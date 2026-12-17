import logging
import sys
import time
import configparser
import os

this_directory=os.path.dirname(os.path.abspath(__file__))

sys.path.append(this_directory+'/../PythonBaseWrapper/src/logic')
sys.path.append(this_directory+'/../PythonBaseWrapper/src/communication')
from TimeSync import TimeSync
from KafkaConsumer import KafkaConsumer
from KafkaProducer import KafkaProducer
from pandapowerApi import pandapowerAPI
from flexibility_grid_adapter import apply_flexibility_dispatch

config = configparser.ConfigParser()
config.read('config.properties')
broker = config["general"]["kafkaBroker"]
registry = config["general"]["schemaRegistry"]
baseDir = "/daceDS/CarlaWrapper/tmp/"
energySchemaPath = this_directory+"/../AvroSchemas/bus.avsc"

import json




class pandapowerWrapper():
    def __init__(self, scenarioID, instanceID):
        self.regexTopic = ["^provision\.simulation\." + scenarioID + "\.energy\.network"]
        self.topicPre = "provision.simulation." + scenarioID + ".energy."
        self.timeTopic = "orchestration.simulation." + scenarioID + ".sync"
        self.scetopic = ['provision.simulation.' + scenarioID + '.scenario']
        self.statusTopic = 'orchestration.simulation.' + scenarioID + '.status'
        self.restopic = ['provision.simulation.' + scenarioID + '.resource']
        self.other_instance_topics = []

        # STEP 07D: optional live FlexAbility dispatch input.
        # Static scenarios do not activate this path.
        self.flexDispatchTopic = (
            self.topicPre + "flexibility.dispatch"
        )
        self.flexDispatchConsumer = None
        self.latestFlexDispatch = {}
        self.useFlexDispatch = False

        self.kid = scenarioID + "." + instanceID
        self.scenarioID = scenarioID
        self.instanceID = instanceID
        self.adoptList = []
        self.parameters = []

        self.producer = KafkaProducer(broker, registry, self.kid, useAvro=True, schemaPath=energySchemaPath)
        self.statusProducer = KafkaProducer(broker, registry, self.kid, useAvro=False)
        self.jsonProducer = KafkaProducer(broker, registry, self.kid + "j", useAvro=False)
        self.consumer = None

        self.waitCounter = 0

        self.idMapping = {}
        # self.roadMapFile = None
        self.sim = None

        self.demoMode = False

    def klog(self, msg):
        print("klog:", self.statusTopic, self.instanceID + ": " + msg)
        self.statusProducer.produce(self.statusTopic, self.instanceID + ": " + msg)

    def publishObservation(self, topic, value):
        # print("trying to publish on topic="+topic+": "+value)
        self.jsonProducer.produce(topic, value, timestamp=self.timeSync.currentLocalTime)

    def wait_for_scenario(self):
        self.klog("Waiting for scenario...")
        consumer = KafkaConsumer(broker, registry, self.scetopic, self.kid + ".sce")

        while True:
            msg = consumer.poll(1.0)
            if msg is None or msg.error():
                continue
            scenario = msg.value()
            self.sce = scenario
            for block in self.sce['buildingBlocks']:
                if block['instanceID'] == self.instanceID:
                    self.sim = block
                    self.klog(f"Found config for {self.instanceID}")
                    break
            if self.sim:
                break
        consumer.stop()

    def get_resources(self):
        ##get resources
        for sim in self.sce['buildingBlocks']:
            if sim['instanceID'] != self.instanceID:
                self.other_instance_topics.append(self.topicPre + sim['instanceID'])
                continue
            self.sim = sim
            for resID, resType in sim["resources"].items():
                if resType == "Network":
                    self.network = resID
            self.responsibility = sim['responsibilities']
            self.observers = sim['observers']
            self.parameters = sim['parameters']

        print("fetching network", self.network, flush=True)
        self.resConsumer = KafkaConsumer(broker, registry, self.restopic, self.kid + ".res")
        while True:
            try:
                print("before polling")
                res = self.resConsumer.poll(1)
                print("polling: ", res)
                if (res is None):
                    continue
                resource = res.value()
                print("received resource! ", resource, flush=True)
                l = -1
                print(((resource['File'] is None) and (resource['FileReference'] is None)), resource['File'],
                      resource['FileReference'])
                if ((resource['File'] is None) and (resource['FileReference'] is None)):
                    continue
                if (resource['File'] is not None):
                    l = len(resource['File'])
                if ((resource['FileReference'] == self.network) and (
                        resource["Type"] == "Network")):  # would take sumo maps aswell
                    print("saving to disk", flush=True)
                    if (resource['File'] != None):
                        resBytes = resource['File']

                        newFile = open(baseDir + self.network, "wb")
                        for byte in resBytes:
                            newFile.write(byte.to_bytes(1, byteorder='big'))

                        newFile.close()

                    break
            except Exception as e:
                print("Unexpected error:", sys.exc_info()[0], flush=True)
                print("Unexpected error:", e, flush=True)
                time.sleep(1)
                print(".", end='', flush=True)
                
    def prepare(self):
        self.klog("started")

        #################################
        ####### 1. get more info ########
        self.wait_for_scenario()
        # fetching resources
        self.get_resources()

        ###############################
        ####### 2. start timing #######
        self.timeSync = TimeSync(broker, registry, self.timeTopic, self.kid + ".time",
                                 self.sce['execution']['syncedParticipants'], logging=False,
                                 timeoutHandler=self.handleTimeout)

        for p in self.regexTopic:
            self.timeSync.addExpectedPattern(p)

        self.useFlexDispatch = (
            str(
                self.parameters.get(
                    "flex_dispatch_source",
                    "profile",
                )
            ).lower()
            == "topic"
        )

        if self.useFlexDispatch:
            print(
                "STEP07D: dynamic FlexAbility dispatch enabled",
                flush=True,
            )
            print(
                "STEP07D: listening on",
                self.flexDispatchTopic,
                flush=True,
            )

            self.timeSync.addExpectedTopic(
                self.flexDispatchTopic
            )
            self.startFlexDispatchConsumer()

        self.timeSync.joinTiming()
        self.producer.create_topics([self.topicPre+"network"])

    def startFlexDispatchConsumer(self):
        if self.flexDispatchConsumer is not None:
            self.flexDispatchConsumer.stop()
            time.sleep(0.2)

        self.flexDispatchConsumer = KafkaConsumer(
            broker,
            registry,
            [self.flexDispatchTopic],
            self.kid + ".flex_dispatch",
            avro=False,
            cb=self.processFlexDispatch,
        )
        self.flexDispatchConsumer.listenInBG()

    def processFlexDispatch(self, inMsg):
        if inMsg is None:
            return

        raw = inMsg.value()

        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")

        data = json.loads(raw)

        step = int(data["step"])
        self.latestFlexDispatch[step] = data

        print(
            f"STEP07D: received dispatch for step {step}: "
            f"{data['individual_setpoints_kw']}",
            flush=True,
        )

        if self.timeSync is not None:
            self.timeSync.notifiyAboutReceivedMessage(
                self.flexDispatchTopic
            )

    def waitForFlexDispatch(self, step, timeout_s=30):
        deadline = time.time() + timeout_s

        while step not in self.latestFlexDispatch:
            if time.time() >= deadline:
                raise RuntimeError(
                    "Timed out waiting for FlexAbility "
                    f"dispatch at step {step}"
                )
            time.sleep(0.05)

        return self.latestFlexDispatch.pop(step)

    def handleTimeout(self):
        print("handleTimeout", flush=True)
        self.startMainConsumer()

    def startMainConsumer(self):
        if (self.consumer is not None):
            self.consumer.stop()
            time.sleep(1)
            self.waitCounter += 1

        if (len(self.timeSync.inferedTopics) > 0):
            print("1 (re)subscribing to", self.timeSync.inferedTopics)
            self.consumer = KafkaConsumer(broker, registry, self.timeSync.inferedTopics, self.kid + "_consumer",
                                          cb=self.processMsg)
        else:
            print("2 (re)subscribing to", self.regexTopic)
            self.consumer = KafkaConsumer(broker, registry, self.regexTopic, self.kid + "_consumer", cb=self.processMsg)

        self.consumer.listenInBG()

    def processMsg(self, inMsg):
        print("\n in processMsg\n")
        if inMsg != None:
            print("== > > > received in ", inMsg.topic(), ", time =", inMsg.timestamp()[1], inMsg.value(), flush=True)
            # notify timesync about received msg
            timestamp = inMsg.timestamp()[1]  # 0 should be TIMESTAMP_CREATE_TIME
            topicBody = inMsg.topic()[len(self.topicPre):]
            subject, tmp = topicBody.split(".", 1)
            print("Subject: ", subject, flush=True)
            if subject == "network":
                line, load = tmp.split(".", 1)
                # special chars
                # edge = edge.replace("---2e", ".")
                realtopic = self.topicPre + subject + "." + line + "." + load
                print(inMsg.topic(), "->", realtopic)
                self.timeSync.notifiyAboutReceivedMessage(realtopic)
            else:
                self.timeSync.notifiyAboutReceivedMessage(subject)
                print(subject, "not supported jet")
                return

    def buses_to_observe(self):
        to_observe = []
        for observer in self.observers:
            if observer["task"] == "publish" and observer["element"] == "bus":
                for bus in observer["filter"].split(', '):
                    if bus not in to_observe:
                        to_observe.append(bus)
        return to_observe

    def run(self):
        print("\n\n_______________run_______________\n\n")
        try:

            self.klog("simulating")

            ### create api bridge and run  ######
            self.api = None
            stepLengthMs = self.sim['stepLength']
            # mapFile = baseDir + self.roadMapFile
            network_file = self.network.split("///")[1]
            step_size = self.sim['stepLength']
            sim_end = self.sce['simulationEnd']
            # print("sim_end", sim_end, "step_size", step_size, "sim_end // step_size", sim_end // step_size)
            n_steps = max(1, sim_end // step_size)
            self.bbConsumer = KafkaConsumer(broker, registry, self.scetopic, self.kid + ".sce")
            self.api = pandapowerAPI(network_file, self.timeSync, self.bbConsumer, self.producer, self.scenarioID, self.other_instance_topics,self.instanceID, step_size, n_steps, to_observe=self.buses_to_observe(), parameters=self.parameters)
            self.startMainConsumer()

            self.api.init(self.responsibility)

            iteration = 0
            while self.timeSync.currentLocalTime < sim_end:

                # 1. ask to proceed
                sssl = stepLengthMs
                self.timeSync.timeAdvance(sssl)

                applied_setpoints_kw = None
                powerflow_converged = False
                grid_metrics = None

                try:
                    self.api.prepareStep(iteration)
                except Exception as e:
                    print("prepareStep catched exception ")
                    print(e)

                    # 3.2. Makefile the sim step simulate

                if self.useFlexDispatch:
                    dispatch_msg = self.waitForFlexDispatch(
                        iteration
                    )

                    planned_setpoints_kw = {
                        k: float(v)
                        for k, v in dispatch_msg[
                            "individual_setpoints_kw"
                        ].items()
                    }

                    # STEP09A:
                    # Start from the planned FlexAbility
                    # dispatch. The execution layer may
                    # modify it due to uncertainty.
                    applied_setpoints_kw = dict(
                        planned_setpoints_kw
                    )

                    uncertainty_mode = str(
                        self.parameters.get(
                            "uncertainty_mode",
                            "none",
                        )
                    ).strip().lower()

                    raw_ev_dropout_steps = (
                        self.parameters.get(
                            "ev_dropout_steps",
                            "",
                        )
                    )

                    if isinstance(
                        raw_ev_dropout_steps,
                        str,
                    ):
                        ev_dropout_steps = [
                            int(x.strip())
                            for x in
                            raw_ev_dropout_steps.replace(
                                ";",
                                ",",
                            ).split(",")
                            if x.strip()
                        ]
                    else:
                        ev_dropout_steps = [
                            int(x)
                            for x in raw_ev_dropout_steps
                        ]

                    if (
                        uncertainty_mode
                        == "ev_dropout"
                        and iteration
                        in ev_dropout_steps
                    ):
                        if "EV1" in applied_setpoints_kw:
                            planned_ev_kw = float(
                                applied_setpoints_kw[
                                    "EV1"
                                ]
                            )

                            applied_setpoints_kw[
                                "EV1"
                            ] = 0.0

                            print(
                                "STEP09A EV DROPOUT "
                                f"step {iteration} | "
                                f"planned_EV1="
                                f"{planned_ev_kw:.6f} kW | "
                                "actual_EV1=0.000000 kW",
                                flush=True,
                            )

                    # STEP09B:
                    # Continuous battery delivery uncertainty.
                    # The battery executes only a fraction
                    # of its planned setpoint.
                    raw_battery_derating_steps = (
                        self.parameters.get(
                            "battery_derating_steps",
                            "",
                        )
                    )

                    if isinstance(
                        raw_battery_derating_steps,
                        str,
                    ):
                        battery_derating_steps = [
                            int(x.strip())
                            for x in
                            raw_battery_derating_steps.replace(
                                ";",
                                ",",
                            ).split(",")
                            if x.strip()
                        ]
                    else:
                        battery_derating_steps = [
                            int(x)
                            for x in
                            raw_battery_derating_steps
                        ]

                    battery_derating_factor = float(
                        self.parameters.get(
                            "battery_derating_factor",
                            "0.5",
                        )
                    )

                    if (
                        uncertainty_mode
                        == "battery_derating"
                        and iteration
                        in battery_derating_steps
                    ):
                        if "B1" in applied_setpoints_kw:
                            planned_b1_kw = float(
                                applied_setpoints_kw[
                                    "B1"
                                ]
                            )

                            actual_b1_kw = (
                                planned_b1_kw
                                * battery_derating_factor
                            )

                            applied_setpoints_kw[
                                "B1"
                            ] = actual_b1_kw

                            print(
                                "STEP09B BATTERY DERATING "
                                f"step {iteration} | "
                                f"planned_B1="
                                f"{planned_b1_kw:.6f} kW | "
                                f"factor="
                                f"{battery_derating_factor:.3f} | "
                                f"actual_B1="
                                f"{actual_b1_kw:.6f} kW",
                                flush=True,
                            )

                    mapped = apply_flexibility_dispatch(
                        self.api.network,
                        applied_setpoints_kw,
                    )

                    print(
                        f"STEP07D: applied step {iteration} "
                        f"to grid: {mapped}",
                        flush=True,
                    )

                try:
                    # todo: compute all steps until next sssl at once
                    self.api.step(iteration)

                    powerflow_converged = bool(
                        self.api.network.converged
                    )

                    if (
                        self.useFlexDispatch
                        and self.api.network.converged
                    ):
                        vm_min = float(
                            self.api.network.res_bus.vm_pu.min()
                        )
                        vm_max = float(
                            self.api.network.res_bus.vm_pu.max()
                        )
                        line_loading = float(
                            self.api.network.res_line[
                                "loading_percent"
                            ].max()
                        )
                        grid_import = float(
                            self.api.network.res_ext_grid[
                                "p_mw"
                            ].iloc[0]
                        )

                        bus1_idx = self.api.network.bus.index[
                            self.api.network.bus["name"]
                            == "Bus1"
                        ].tolist()[0]

                        bus2_idx = self.api.network.bus.index[
                            self.api.network.bus["name"]
                            == "Bus2"
                        ].tolist()[0]

                        bus1_voltage = float(
                            self.api.network.res_bus.at[
                                bus1_idx, "vm_pu"
                            ]
                        )

                        bus2_voltage = float(
                            self.api.network.res_bus.at[
                                bus2_idx, "vm_pu"
                            ]
                        )

                        trafo_loading = float(
                            self.api.network.res_trafo[
                                "loading_percent"
                            ].max()
                        )

                        grid_metrics = {
                            "bus1_voltage_pu":
                                bus1_voltage,
                            "bus2_voltage_pu":
                                bus2_voltage,
                            "voltage_min_pu":
                                vm_min,
                            "voltage_max_pu":
                                vm_max,
                            "line1_loading_percent":
                                line_loading,
                            "trafo_loading_percent":
                                trafo_loading,
                            "grid_import_kw":
                                grid_import * 1000.0,
                        }

                        print(
                            f"STEP07D GRID step {iteration}: "
                            f"V=[{vm_min:.5f}, {vm_max:.5f}] pu | "
                            f"line={line_loading:.3f}% | "
                            f"grid_import={grid_import:.5f} MW",
                            flush=True,
                        )
                except Exception as e:
                    print("step catched exception ")
                    print(e)
                # 4. process

                try:
                    self.api.processStep(iteration)
                except Exception as e:
                    print("processStep catched exception ")
                    print(e)

                if (
                    self.useFlexDispatch
                    and applied_setpoints_kw is not None
                ):
                    flex_applied_topic = (
                        self.flexDispatchTopic.rsplit(
                            ".", 1
                        )[0]
                        + ".applied"
                    )

                    feedback = {
                        "step": iteration,
                        "applied_setpoints_kw":
                            applied_setpoints_kw,
                        "powerflow_converged":
                            powerflow_converged,
                        "grid": grid_metrics,
                    }

                    self.jsonProducer.produce(
                        flex_applied_topic,
                        json.dumps(feedback),
                        timestamp=
                            self.timeSync.currentLocalTime,
                    )

                    print(
                        "STEP07E: published applied "
                        f"feedback step {iteration}: "
                        f"{feedback}",
                        flush=True,
                    )

                try:
                    self.api.postStep(iteration, self.timeSync.currentLocalTime)
                except Exception as e:
                    print("postStep catched exception ")
                    print(e)
                iteration = iteration + 1
            self.klog("finished")

        except Exception as e:
            print("main loop catched exception - vvvvvvvv")
            print(e)
            print("main loop catched exception - ^^^^^^^")

        finally:
            self.api.write_results()
            if self.api is not None:
                self.api.destroy()
            if self.consumer is not None:
                self.consumer.stop()

            if self.flexDispatchConsumer is not None:
                self.flexDispatchConsumer.stop()

            if self.timeSync is not None:
                self.timeSync.leaveTiming()
def main():
    if len(sys.argv) > 2:
        scenarioID, instanceID = sys.argv[1], sys.argv[2]
    else:
        print("Usage: python pandapowerWrapper.py <scenarioID> <instanceID>")
        sys.exit(1)

    try:
        wrapper = pandapowerWrapper(scenarioID ,instanceID)
        print("created Wrapper:", wrapper)

        wrapper.prepare()
        wrapper.run()

    except KeyboardInterrupt:
        print('\nCancelled by user. Bye!')


if __name__ == '__main__':
    main()
