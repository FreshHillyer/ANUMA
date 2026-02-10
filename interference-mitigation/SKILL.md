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
2. **Key process system info:** Run the local collector `scripts/collect_system_info.py <tid> [tid ...] --md`. From the output, **record key thread CPU locations** (`task_current_cpu` / `psr`) and **key thread NUMA locations** (from `lscpu` NUMA-CPU mapping: which node each key CPU belongs to).
3. **Interference candidates and pressure:** Run the interference collector. Pass key **TIDs** so it can report pressure on key CPUs/NUMA. It outputs **resource pressure** (loadavg, n_cpus, load_per_core, **key_cpus**, **key_numa_nodes**, **per_cpu_util** when available, numa_memory used_pct per node, optional cpu_idle) and **candidates**. Use `--top N` (e.g. `--top 30`) to limit to top N processes by %cpu. Pass key process PIDs as `--exclude-pid` and key TIDs as `--key-tid` for key-CPU/key-NUMA pressure.
   ```sh
   python3 scripts/collect_system_info.py <key_tid1> <key_tid2> ... --md
   python3 scripts/collect_interference.py --exclude-pid <key_pid1>,<key_pid2>,... --key-tid <key_tid1>,<key_tid2>,... --top 30 --md
   ```
   **Important:** If `--key-tid` is not passed, manually note from Phase 2 output which CPUs and NUMA nodes the key threads run on — identification in Phase 3 must use these.

---

## Phase 3: Interference Source Identification and Classification

**Pressure-first rule:** Do **not** treat a candidate as an interferer solely because it shares the same CPU/NUMA as key processes. Use **resource pressure** to decide — but pressure must be evaluated **where it matters**: on the CPUs and NUMA nodes where key threads run, not only system-wide averages.

**Key-CPU / Key-NUMA perspective (do not be masked by averages):**

- **System-wide or average pressure can hide severe interference.** Example: only the CPU(s) where the inference thread runs are under heavy load; overall loadavg and load_per_core_1m stay low because other cores are idle. That is still serious CPU interference for the key thread.
- **Always consider pressure local to key threads:**
  - **Key CPUs:** The CPU(s) where key threads currently run (from Phase 2 `task_current_cpu` / `psr`). Check whether candidates run on the same CPU (`psr` equal to a key CPU) or have overlapping `Cpus_allowed` with key cores, and whether **that/those key CPU(s)** show high utilization (e.g. from `per_cpu_util` or from candidates’ combined %cpu on that core). High contention on the key CPU alone is enough to tag CPU interferers, even when load_per_core_1m or avg_idle is “fine”.
  - **Key NUMA nodes:** The NUMA node(s) that contain the key CPUs (from `lscpu` NUMA-CPU mapping). Check NUMA memory pressure (`used_pct`) and bandwidth on **those nodes**; candidates sharing the same node with high memory/bandwidth use can be interferers even if other nodes are idle.

**Rules:**

- **Only tag as interferer when there is actual resource pressure** — but pressure is evaluated on **key CPUs and key NUMA nodes** first. If the key node’s used_pct is low and the key CPU(s) have no competing high-%cpu processes, then sharing has little impact; do not tag or downgrade severity.
- **High pressure on key resources** (any of the following) → tag interferers that share that resource:
  - Key NUMA node(s): used_pct high (e.g. >70–80%), or candidate with high memory/bandwidth on that node.
  - Key CPU(s): load or utilization on **that CPU** high (e.g. from per_cpu_util, or multiple processes with same psr and high %cpu); or candidate has same `psr` as key thread and non-trivial %cpu or high nonvoluntary_ctxt_switches.
- **Do not let “low system average” override local evidence:** If system load_per_core_1m or cpu avg idle looks relaxed but key thread’s CPU or NUMA node is under pressure, treat it as high severity for that key resource.

For detailed type definitions (including localized CPU pressure) and mitigation options, see [reference/interference_types.md](reference/interference_types.md).

**Output:** Interference source report:

```markdown
## Interference Summary
(Brief summary by type: CPU, Cache, Network, HCCS, I/O, NUMA remote.)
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

**Example:** 假设节点1（CPU 24-47）是空闲的，节点4上存在干扰进程

```sh
INTERFERER_NODE4="pid1 pid2 pid3"  # 替换为节点4的实际进程ID

# 阶段1：将节点4的干扰进程迁移到节点1（CPU 24-47）
for pid in $INTERFERER_NODE4; do
    if [ -d "/proc/$pid" ]; then
        taskset -cp 24-47 "$pid" > /dev/null 2>&1
        migratepages "$pid" 4 1 > /dev/null 2>&1
    fi
done
# 阶段2：为所有迁移的进程调整优先级
ALL_INTERFERERS="$INTERFERER_NODE4 $INTERFERER_NODE5"
for pid in $ALL_INTERFERERS; do
    if [ -d "/proc/$pid" ]; then
        renice -n 15 -p "$pid" > /dev/null 2>&1
        ionice -c 3 -p "$pid" > /dev/null 2>&1
    fi
done
```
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