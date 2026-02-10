---
name: interference-mitigation
description: Identifies processes/threads that interfere with key processes (CPU, cache, memory bandwidth, network, HCCS/bandwidth, disk I/O) and generates or executes migration or limitation strategies. Use when the user mentions interference optimization.
---

# Inference Interference Source Identification and Mitigation

This skill identifies **interference source** processes/threads that compete with key inference processes for CPU, cache, memory bandwidth, network, HCCS/bandwidth, or disk I/O, then generates or executes **migration or limitation** strategies to mitigate them. It complements ANUMA: run ANUMA for core affinity of key processes, then run this skill to migrate/limit interferers.

**Scenario:** NPU/GPU inference workloads, Linux. **Prerequisites:** root or CAP_SYS_NICE for taskset/cgroups/migratepages; user confirmation before executing mitigation.

**Workflow:** Key Process Discovery → System & Interference Data Collection → Interference Source Identification → Mitigation Strategy Generation → Implementation & Verification.

---

## Phase 1: Key Process/Thread Discovery

If already have key PIDs/TIDs, **skip to Phase 2**. If not, identify the inference process group and key PIDs/TIDs.

1. Use **WebFetch** for vllm-ascend/vllm docs if needed. Locate active inference process groups:
   ```sh
   npu-smi info
   ```
2. Enumerate key threads (filter with grep to avoid verbose output):
   ```sh
   ps -T -p <pid> -o pid,tid,comm | grep xxx
   ```
3. Record key processes/threads in a table:

| PID/TID | Name | Role | Key Function |
|---------|------|------|--------------|
| ...     | ...  | ...  | ...          |

---

## Phase 2: System Information and Interference Candidate Collection

1. **Apply synthetic load to maintain service pressure:** Run `scripts/benchmark.sh` **20 seconds before system information collection**. To ensure `scripts/benchmark.sh` keeps running enven if the terminal is closed, use `nohup` to launch the workload.
   ```sh
   nohup bash scripts/benchmark.sh &
   ```
   Wait ~20 seconds before collecting.
2. **Key process system info:** Run the local collector `scripts/collect_system_info.py <tid> [tid ...] --md`
3. **Interference candidates and pressure:** Run the interference collector. It outputs **resource pressure** (loadavg, n_cpus, load_per_core, numa_memory used_pct per node, optional cpu_idle) and **candidates**. Use `--top N` (e.g. `--top 30`) to limit to top N processes by %cpu. Pass key process PIDs from Phase 1 as `--exclude-pid pid1,pid2,...`.
   ```sh
   python3 scripts/collect_interference.py --exclude-pid <key_pid1>,<key_pid2>,... --top 30 --md
   ```

---

## Phase 3: Interference Source Identification and Classification

**Pressure-first rule:** Do **not** treat a candidate as an interferer solely because it shares the same CPU/NUMA as key processes. Use the **resource pressure** from Phase 2 (loadavg, load_per_core, numa_memory used_pct, cpu_idle) to decide:

- **Only tag as interferer when there is actual resource pressure.** If NUMA memory pressure (used_pct) on the node is low, CPU pressure (load_per_core or low idle) is low, or bandwidth pressure is low, sharing that resource has little impact — do **not** tag as interferer or downgrade severity.
- **High pressure** examples: NUMA node used_pct high (e.g. >70–80%); load_per_core_1m high (e.g. >0.8); cpu avg idle low (e.g. <20%); or evidence of bandwidth contention. In those cases, candidates that share the same NUMA/CPU with key processes can be tagged as interferers.

For detailed type definitions and mitigation options, see [reference/interference_types.md](reference/interference_types.md).

**Output:** Interference source report:

```markdown
## Interference Summary
(Brief summary by type: CPU, Cache, Network, HCCS, I/O, NUMA remote.)

## Interference Source List
| PID | Comm | Interference Type(s) | Evidence / Severity |
|-----|------|---------------------|----------------------|
| ... | ...  | CPU, Cache           | same psr, high %cpu |
| ... | ...  | Network              | high net traffic    |
```

---

## Phase 4: Mitigation Strategy Generation

**Actions:** For each interference source, generate **executable** mitigation commands. Prefer **migration** first, then **limitation**.

- **Migration:** `taskset -cp <cpu_list> <pid>` to move interferer to cores/NUMA away from key processes; optionally `migratepages <pid> <from_nodes> <to_nodes>`.
- **Limitation:** `nice -n 19` or `renice -n 19 -p <pid>`; `ionice -c 3 -p <pid>` for I/O; cgroups (e.g. `cpu.max`, `cpuset.cpus` excluding key cores, `memory.max`) if available.
- **Order:** List migration commands first, then limitation. Do **not** apply any action to key process PIDs.

**Output:** Save the script as `tmp/mitigate_interference.sh`. Use [reference/mitigate_interference.sh.example](reference/mitigate_interference.sh.example) as format reference. 
- If `tmp/mitigate_interference.sh` already exists, remove the old one.
- Output the commands to a file named `mitigate_interference.sh` UNDER the `tmp/` of SKILL DIRECTORY. 

---

## Phase 5: Implementation and Verification

1. Run `scripts/benchmark.sh` silently, record the benchmark performance before optimization.
2. Execute `tmp/mitigate_interference.sh` silently, do affnity implementation. Verify with `taskset -p <pid>` or check `/proc/<pid>/status` fields `Cpus_allowed`/`Mems_allowed` to confirm conformance to strategy.
3. Run `scripts/benchmark.sh` silently, record the benchmark performance after optimization.

**Output:** The affinity performance.

```markdown
# Optimization Results
```
---