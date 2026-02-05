---
name: inference-core-binding-optimization
description: Use this skill to optimize inference workloads for latency and throughput by performing process/thread-level affinity and NUMA placement tuning on the host system. This skill is focused on optimizing host-side deployments of key inference processes/threads via CPU core binding and memory affinity, enhancing host-side performance.
---

# Host-Side Optimization for Inference Workloads

This skill is dedicated to host-side deployment optimizations aimed at eliminating long-tail latency and latency jitter resulting from suboptimal topology distribution. For identified key processes and threads in inference workloads, the skill proceeds through: **System Information Collection → Bottleneck Analysis → Core Affinity Strategy Generation → Affinity Implementation**.

## Scenario
NPU hardware, vllm-ascend inference workloads, Linux systems
---

## Workflow Summary

| Step    | Name                          | Main Output                          |
|---------|-------------------------------|--------------------------------------|
| Phase 1 | Key Process/Thread Discovery  | List of key processes/threads (roles)|
| Phase 2 | System Information Collection | System information                   |
| Phase 3 | Bottleneck Analysis           | Bottleneck analysis report           |
| Phase 4 | Core Affinity Strategy        | List of executable affinity commands |
| Phase 5 | Affinity Implementation       | Execution & verification report      |

---

### Phase 1: Key Process/Thread Discovery


If already have key PIDs/TIDs, skip to Phase 2. If not, identify the inference process group and key PIDs/TIDs.

1. Use **WebFetch** to consult vllm-ascend (`https://docs.vllm.ai/en/latest/design/arch_overview/#class-hierarchy`), vllm (`https://docs.vllm.ai/en/latest/`), and other relevant sources to identify all key processes/threads in the associated process groups and their respective roles.
2. Identify currently active inference process groups.
```sh
npu-smi info
```
Locate parent process groups and enumerate all threads within those groups. **Always use `grep` to filter for critical threads** to prevent overly verbose output:
```
ps -T -p <pid> -o pid,tid,comm | grep xxx
```
3. Record the most important threads (top 20–30) in the following table:

| PID/TID | Name | Role | Key Function |
|---------|------|------|--------------|
| ...     | ...  | ...  | ...          |
| ...     | ...  | ...  | ...          |

---

### Phase 2: System Information Collection

**Input:** Key process/thread list from Phase 1 (at minimum, all target **tids** to collect).

**Actions:**
1. **Apply synthetic load to maintain service pressure:** Read the `load_command` from `config/load_command.yaml` and start the command **20 seconds before system information collection** (execute in background to ensure active workload persists during collection). Wait ~20 seconds before collecting.
2. **Run the collection script:** Invoke `scripts/collect_system_info.py <tid> [tid ...] --md` to collect system information and summarize results in structured form.
3. **Verify sufficiency of key data:** Ensure the output includes the following information:
    - NPU topology
    - CPU topology
    - Current PID–NPU mapping
    - CPU affinity status
    - Process memory distribution
    - Cache usage

If sufficient, **avoid extra tooling**; if insufficient, **supplement with additional tools** to gather what is required.

---

### Phase 3: Bottleneck Analysis

**Expert Guidelines:**
- In multi-worker parallel computation, overall latency is governed by the slowest worker. For best results, worker processes should be deployed in a **physically symmetric** way to ensure comparable latency across all workers.
- LLC cache misses increase memory access latency significantly. Threads responsible for operator dispatch are extremely latency-sensitive; ensure, where NUMA resources permit, that operator dispatch threads’ NUMA node does not host other cache-intensive threads, to reduce cache misses.
- Operator dispatch threads are sensitive to NPU affinity—affinity to the relevant NPU node boosts dispatch speed.
- For all communication-heavy links, physical proximity in topology improves performance.
- Threads can be bound at CPU granularity to better leverage L1/L2 cache.
- Neighboring NUMA nodes are physically closer; when preferred NUMA is heavily loaded, migrating nearby threads to adjacent NUMA nodes can help.
- Worker process placement should be **physically symmetric** to the CPU topology for consistent worker latencies.

**Actions:**
Analyze potential bottlenecks for hot processes/threads, including (but not limited to):
- Topology misalignment—for example, operator dispatch threads not on NUMA nodes affiliated with their NPU, leading to slowdowns.
- L3 cache contention—e.g., operator dispatch thread shares NUMA with another cache-heavy thread, increasing cache misses and memory access latency.
- Significant inter-process/thread communication between entities that are deployed with high physical/NUMA distance, causing increased latency.
- Over-concentration of affinity on particular CPUs, leading to high resource occupancy and scheduling conflicts.
- Excessive memory usage on a single NUMA node, causing frequent memory page-ins/outs and degraded memory performance.

**Output:** Bottleneck analysis report:
```markdown
## Bottleneck Summary
(Topology affinity, cache, communication, CPU affinity distribution, network, memory, etc.)

## Hot Process/Thread & Bottleneck Mapping
| PID/TID | Name | Role | Key Function | Main Bottleneck/Evidence |
|---------|------|------|--------------|--------------------------|
| ...     | ...  | ...  | ...          | ...                      |
| ...     | ...  | ...  | ...          | ...                      |
```

---

### Phase 4: Core Affinity Strategy Generation

**Input:** Key process/thread list (Phase 1) + bottleneck analysis report (Phase 3).

**Actions:** Based on the bottleneck analysis, recommend CPU/core affinity (using `taskset`) for each target **PID or TID**, outputting an **executable list of commands** detailing sequence and any special notes.

**Output:** Executable affinity script. Save the final script as `bindcore.sh` in the `scripts` directory, to be used for Phase 4 implementation. Refer to `reference/bindcore.sh` as an example.

**Affinity Strategy Output Template:**

```markdown
# Core Affinity Strategy
| Process/Thread (PID) | Recommended Command                 |
|----------------------|-------------------------------------|
| ...                  | taskset -cp <cpu_list> <pid>        |
| ...                  | migratepages <pid> <from-nodes> <to-nodes> |

## Save the final script as `bindcore.sh` in the `scripts` directory
...
```

---

### Phase 5: Affinity Implementation

**Input:** Generated affinity command list and order from Phase 4; confirm with user whether to proceed.

**Actions:**
1. Execute affinity commands from `bindcore.sh`. For running processes/threads, use `taskset` or `numactl` as appropriate.
2. **Verification:** For each modified process/thread, verify with `taskset -p <pid>` or check `/proc/<pid>/status` fields `Cpus_allowed`/`Mems_allowed` to confirm conformance to strategy.
3. On failure of any command: log the failed command and error message, proceed with the remaining commands, and summarize all failures in the final report.

**Output:** Execution and validation report (can be merged into the “Optimization Result Report”).

**Optimization Result Report Template:**

```markdown
# Inference Core Affinity Optimization Result Report

## Key Processes/Threads & Pre-Affinity Status
- List: (as per Phase 1)
- CPU/NUMA Summary: (from Phase 2 collection)

## Executed Affinity Strategy
- Command list with execution result (success/failure)

## Performance Comparison (Optional)
- Pre- and post-affinity metrics (supplied by user or monitoring system)
```
