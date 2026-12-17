# Flexibility + DaceDSX Co-Simulation Project

## Project Title

Simulation-based extension of flexibility concept for aggregated distributed energy systems

## 1. Project Goal

This project extends the FlexAbility concept from individual battery / EV flexibility to a heterogeneous DER portfolio and integrates it into a DaceDSX-based co-simulation environment.

Implemented DER types:

- Stationary battery
- Electric vehicle
- Photovoltaic system
- Household load
- Heat pump

Main capabilities:

- individual DER flexibility calculation
- aggregate flexibility calculation
- disaggregation of aggregate requests
- actual execution feedback
- pandapower grid simulation
- DaceDSX / Kafka co-simulation
- centralized flexibility control
- control strategy comparison
- execution uncertainty
- communication delay
- packet-loss experiments

---

## 2. Sign Convention

Power convention used throughout the project:

- positive kW = consumption / charging / grid import
- negative kW = generation / discharge / grid injection

---

## 3. Main Components

### FlexAbilityWrapper

Calculates individual and aggregate DER flexibility.

Responsibilities:

- DER state handling
- flexibility calculation
- aggregation
- request handling
- disaggregation
- dispatch publication
- actual-delivery feedback
- CALC / COMM / REQ / PLAN / DELIV tracking

### ControllerWrapper

Supported controller modes include:

- profile
- midpoint
- grid_min_import
- peak_shaving

The main final controller is:

peak_shaving

with a 60 kW grid-import target.

### pandapowerWrapper

Maps individual DER setpoints to the electrical network and performs power-flow calculations.

Also provides:

- actual applied setpoints
- bus voltages
- line loading
- transformer loading
- grid-import power
- execution uncertainty layer

---

## 4. Main Kafka Data Flow

Normal closed-loop workflow:

Flexibility
    |
    | aggregate flexibility
    v
Controller
    |
    | aggregate request
    v
Flexibility
    |
    | individual dispatch
    v
Pandapower
    |
    | actual applied feedback
    v
Flexibility

Main topics:

- flexibility.aggregate
- flexibility.request
- flexibility.dispatch
- flexibility.applied

---

## 5. Flexibility Tracking

The final implementation distinguishes:

CALC
Calculated physical aggregate flexibility.

COMM
Flexibility communicated to the controller.

REQ
Controller request.

PLAN
Planned aggregate dispatch after clipping/disaggregation.

DELIV
Actually delivered aggregate power.

The implementation also records:

Ecomm = COMM - CALC

and

Edelivery = PLAN - DELIV

This allows execution uncertainty and communication impairments to be analysed separately.

---

## 6. Grid Mapping

DER mapping in pandapower:

- B1 -> storage at Bus1
- EV1 -> storage at Bus2
- PV1 -> sgen at Bus2
- H1 -> load at Bus2
- HP1 -> load at Bus2

---

## 7. Final Control Experiments

### No-Flex

No centralized flexibility management.

### Midpoint Controller

Selects the midpoint of the communicated flexibility interval.

Used mainly as a closed-loop control benchmark.

### Greedy Grid-Min-Import

Selects the minimum feasible aggregate power.

Reduces grid import strongly but may consume flexibility too early.

### 60 kW Peak-Shaving

Uses a feed-forward grid-import target of 60 kW.

This provides the main controlled operating case.

Final comparison results are located in:

_data/results/step08_all_strategies/

---

## 8. Uncertainty Experiments

### EV Dropout

Scenario:

step09a_ev_dropout_01.json

EV1 unexpectedly becomes unavailable during selected timesteps.

This produces:

PLAN != DELIV

and non-zero delivery error.

### Battery Derating

Scenario:

step09b_battery_derating_01.json

B1 executes only 50% of its planned power during selected timesteps.

This represents continuous partial delivery uncertainty.

Final comparison:

_data/results/step09_uncertainty_comparison/

---

## 9. Communication Experiments

### One-Step Delay

Scenario:

step10a_one_step_comm_delay_01.json

The controller receives the previous timestep's flexibility interval.

Therefore:

CALC(t) != COMM(t)

### Packet Loss

Scenario:

step10b_packet_loss_01.json

At selected loss steps, the controller uses the last successfully communicated aggregate flexibility.

Final comparison:

_data/results/step10_communication_comparison/

---

## 10. Main Final Scenarios

Final experiment scenarios:

- step07g_midpoint_controller_smoke_06.json
- step08b_grid_min_import_01.json
- step08b_peak_shaving_60kw_01.json
- step09a_ev_dropout_01.json
- step09b_battery_derating_01.json
- step10a_one_step_comm_delay_01.json
- step10b_packet_loss_01.json

---

## 11. Final Result Directories

Control strategies:

_data/results/step08_all_strategies/

Uncertainty:

_data/results/step09_uncertainty_comparison/

Communication:

_data/results/step10_communication_comparison/

Final project summary:

_data/results/final_evaluation/

---

## 12. Final Analysis Scripts

Main scripts:

scripts/export_step08a_no_flex_results.py

scripts/compare_step08_all_strategies.py

scripts/compare_step09_uncertainty.py

scripts/compare_step10_communication.py

scripts/build_final_evaluation.py

---

## 13. Running SimService

Terminal 1:

cd $PROJECT_ROOT/DaceDSX-main/SimService/target

java -jar SimService-0.1-jar-with-dependencies.jar

---

## 14. Sending a Scenario

Example: final 60 kW peak-shaving experiment.

Terminal 2:

cd $PROJECT_ROOT/DaceDSX-main/SimService/target

java -jar SendScenarioObject.jar \
$PROJECT_ROOT/DaceDSX-main/_data/scenarios/step08b_peak_shaving_60kw_01.json

---

## 15. Final Analysis

Rebuild final evaluation results:

cd $PROJECT_ROOT/DaceDSX-main

python3 scripts/build_final_evaluation.py

Expected final reproducibility result:

OVERALL: PASS

---

## 16. Main Experimental Conclusions

1. Heterogeneous DER flexibility can be represented through a common interface and aggregated into a single feasible interval.

2. Closed-loop DaceDSX integration allows aggregate requests to be disaggregated, executed in pandapower, and fed back into DER states.

3. Midpoint control demonstrates closed-loop operation but does not provide an explicit grid objective.

4. Greedy minimum-power control reduces grid import strongly but consumes future flexibility aggressively.

5. Target-based peak shaving provides a better compromise between grid-import reduction, network loading, voltage behaviour, and flexibility preservation.

6. EV dropout and battery derating create measurable differences between planned and delivered flexibility.

7. Actual applied-power feedback modifies later DER states and therefore future flexibility.

8. Communication delay and packet loss produce CALC-to-COMM errors.

9. In the tested communication scenarios, stale information does not cause delivery failure because controller requests remain within the actual feasible flexibility interval.

---

## 17. Final Project Status

Core flexibility implementation: completed

DaceDSX integration: completed

Pandapower integration: completed

Closed-loop feedback: completed

Control strategy experiments: completed

Uncertainty experiments: completed

Communication experiments: completed

Final evaluation: completed

Remaining tasks:

- final technical sanity check
- thesis/report writing
