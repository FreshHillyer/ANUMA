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


If already have key PIDs/TIDs, **skip to Phase 2**.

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

**Actions:**
1. **Apply synthetic load to maintain service pressure:** Read the `init_command` from `config/load_command.yaml` and start the command **20 seconds before system information collection** (execute in background to ensure active workload persists during collection). Wait ~20 seconds before collecting.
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

**Actions:** Based on the bottleneck analysis, recommend CPU/core affinity (using `taskset`) for each target **PID or TID**, outputting an **executable list of commands** detailing sequence and any special notes.

* **Example**:
Assume I'm assigning numa 0 to process 1000(with threads 1000~1010, among wich thread 1002 and 1003 are important threads):

Assmue Numa 0 has CPU 0-23, and Numa 1 has CPU 24-47.

Then I should:
- `migratepages 1000 all 0` to migrate the process memory to NUMA 0
- `taskset -acp 0-7 1000` to assign the default cpu list for process 1000
- `taskset -cp 8-15 1002` to assign the cpu list for important thread 1002
- `taskset -cp 16-23 1003` to assign the cpu list for important thread 1003


Similarly, I'm assigning numa 1 to process 2000(with threads 2000~2010, among wich thread 2002 and 2003 are important threads) to avoid resource contention with process 1000:
- `migratepages 2000 all 1` to migrate the process memory to NUMA 1
- `taskset -acp 24-31 2000` to assign the default cpu list for process 2000
- `taskset -cp 32-39 2002` to assign the cpu list for important thread 2002
- `taskset -cp 40-47 2003` to assign the cpu list for important thread 2003

If some process are less important, they can share the resources:
- `migratepages 3000 all 2-7` to migrate the process memory to NUMA 1
- `taskset -acp 24-191 3000` to assign the cpu list for process 3000 without splitting the cpu list for important threads and less important threads, because the process is less important and we don't care about the resource contention within the process. But we assign the cpu list not overlapping with the cpu list of process 1000/2000 to avoid resource contention between process 3000 and process 1000/2000.

example:
```bash 
# Worker 1
migratepages 1000 all 0 && \
taskset -acp 0-7 1000
# Worker 1 Key threads
taskset -cp 8-15 1002 && \
taskset -cp 16-23 1003

# Worker 2
migratepages 2000 all 1 && \
taskset -acp 24-31 2000
# Worker 2 Key threads
taskset -cp 32-39 2002 && \
taskset -cp 40-47 2003

# Others
migratepages 3000 all 2-7 && \
taskset -acp 48-191 3000
```
**NOTE**: 
  - NEVER Create new conventions in your affinity strategy
  - Don't be too wordy in the script, no need for `echo`

- If `bindcore.sh` already exists, remove the old one.
- Output the commands to a file named `bindcore.sh` UNDER the `tmp/` of SKILL DIRECTORY. 

---

### Phase 5: Affinity Implementation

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
```

### 