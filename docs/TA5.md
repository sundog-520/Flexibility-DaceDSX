# NFDI4Energy TA5 · Proposed simulation requirements

These recommendations derive from a single fleet with one controller. A hierarchy of aggregators remains future work. The proposed tests below describe how a future implementation could be evaluated.

| Setting | Required behavior for a hierarchical study | Proposed acceptance test |
| --- | --- | --- |
| Topology | Assign unique node IDs, parent IDs, grid connection points and device membership. Reject cycles and duplicate membership. | Split the five devices into two groups. Verify that every leaf contributes once and that invalid topologies fail before startup. |
| Time | Specify start, horizon, physical step duration, logical tick mapping, message deadlines and synchronization roles. | Delay one child report by a step. Record its age and the parent decision at the deadline. |
| Flexibility | Exchange time-stamped lower and upper bounds in kW with a sign convention, validity period and absolute or baseline-relative reference. | For independent devices without network constraints, compare the root interval with the sum of the five leaf intervals. |
| Allocation | Specify the strategy and clipping rule at every node. Retain the requested, assigned, planned and delivered power separately. | Request a value beyond a bound. Check clipping, fixed-width intervals, individual limits and conservation at each parent. |
| Grid feasibility | Configure network data, node mapping, voltage and loading limits and the action taken on failed convergence. | Introduce a binding feeder limit. Flag an infeasible dispatch even if each device respects its own bounds. |
| Disturbances | Define affected nodes, start and end steps, derating factors, message age limits and fallback behavior. Separate simulated stale values from real transport faults. | Apply EV dropout and battery derating separately. Compare the resulting delivery error with stale-bound cases. |
| Evidence | Record input hashes, software versions, seed, scenario ID, node and step IDs, bounds, requests, feedback, grid import, convergence and constraint violations. | Repeat a fixed run from a clean checkout and compare per-step records using documented tolerances. |

For a first comparison, hold device inputs, network and controller fixed. Compare flat and two-level dispatch under the same request sequence. Report the first divergent step and distinguish allocation effects from network losses and stale messages. The [reference study](../README.md) provides flat-fleet baselines only.
