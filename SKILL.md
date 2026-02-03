---
name: inference-core-binding-optimization
description: After user provides key PIDs/TIDs and their roles, perform potential bottleneck analysis, generate core-binding strategy, and apply it. Use when user mentions core binding, inference optimization, taskset, numactl, or ANUMA.
---

# Inference Core Binding Optimization (Simplified)

User provides a few **key PIDs/TIDs and their key roles**. Agent then performs: **potential bottleneck analysis → generate core-binding strategy → implement core binding**.

---

## When to Use

- User mentions core binding, inference optimization, hotspot processes (threads), taskset, numactl, or ANUMA.
- User can provide PIDs (or TIDs) of key processes/threads and their roles, and wants direct bottleneck analysis and binding implementation.

---

## Prerequisites & Configuration

- **Environment**: Target is Linux; requires `taskset`, `numactl`, `npu-smi`, `jq`. Core binding and verification run on the target machine.
- **Collection script**: `scripts/collect_bottleneck_info.py` (single call with **tid** list; focuses only on the specified threads; outputs JSON or `--md` summary; pid is resolved from tid by the script).

---

## Workflow (Four Steps)

| Step | Name | Main Output |
|------|------|-------------|
| Step 1 | Input key PIDs/TIDs and roles | Key process (thread) list with roles |
| Step 2 | Potential bottleneck analysis | Bottleneck analysis report |
| Step 3 | Generate core-binding strategy | Executable binding command list |
| Step 4 | Implement core binding | Execution and verification report |

---

### Step 1: Input Key PIDs/TIDs and Roles

**Input**: Provided by the user.

**Requirement**: User gives several key **PIDs** (or **TIDs** to bind) and briefly describes each **key role** (e.g. main inference process, Worker, operator-dispatch thread).

**Action**: Organize user input into a "key process (thread) list" for later steps.

**Output template**:

```markdown
## Key Process (Thread) List
| PID/TID | Name/Role | Key Role |
|---------|-----------|----------|
| ...     | ...       | ...      |
```

---

### Step 2: Potential Bottleneck Analysis

**Input**: Key process (thread) list from Step 1 (at least the **tid**s to collect).

**Actions**:
1. **Collect**: Call once `scripts/collect_bottleneck_info.py <tid> [tid ...] [--md]` to get a structured summary for those key threads (CPU affinity / allowed CPUs, current CPU/NUMA, thread CPU usage, plus minimal global context like load and CPU/NUMA topology).
2. **Analyze**: From the summary, analyze potential bottlenecks (topology affinity, L3 contention, cross-NUMA traffic, core-binding concentration, single-NUMA memory pressure, etc.) and output using the template below.

**Output**: Potential bottleneck analysis report (markdown), for use in Step 3 to generate binding strategy.

**Bottleneck analysis report template**:

```markdown
# Potential Bottleneck Analysis Report

## Bottleneck Summary
(Topology affinity, Cache, Communication, Core-binding distribution, Memory, etc.)

## Hotspot Processes (Threads) and Bottlenecks
| PID | Process (Thread) Name/Role | Main Bottleneck/Basis |
|-----|----------------------------|------------------------|
| ... | ...                        | ...                    |
```

**Analysis points** (see [bottleneck.md](bottleneck.md)): topology affinity, LLC contention, cross-NUMA communication, over-concentrated binding, single-NUMA memory pressure.

---

### Step 3: Generate Core-Binding Strategy

**Input**: Key process (thread) list from Step 1 + potential bottleneck analysis report from Step 2.

**Action**: From the bottleneck analysis, for each key **PID (or TID)** suggest CPU affinity (taskset) or NUMA binding (numactl); output an **executable command list** plus execution order and notes.

**Output**: Executable core-binding command list for Step 4.

**Core-binding strategy output template**:

```markdown
# Core Binding Strategy

## Running Processes (Threads)
| Process (Thread) / PID | Suggested Command |
|------------------------|-------------------|
| ...                    | taskset -cp <cpu_list> <pid> |

## Execution Order & Notes
...
```

---

### Step 4: Implement Core Binding

**Input**: Core-binding command list and execution order from Step 3.

**Actions**:
1. Execute binding commands **one by one** (use taskset or numactl for running processes/threads).
2. **Verify**: For each bound process/thread, run `taskset -p <pid>` or check `Cpus_allowed`/`Mems_allowed` in `/proc/<pid>/status` to confirm alignment with the strategy.
3. If a command fails: record the failed command and error, continue with the rest; summarize failures in the final report.

**Output**: Execution and verification report (can be merged into "Optimization Result Report").

**Optimization result report template**:

```markdown
# Inference Core Binding Optimization Results Report

## Key Processes (Threads) and Pre-Binding State
- List: (same as Step 1)
- CPU/NUMA summary: (from Step 2 collection)

## Executed Core Binding Strategy
- Command list and results (success/failure)

## Post-Binding Verification
| Process (Thread) / PID | Expected CPU/NUMA | Actual (taskset/proc) | Match |
|------------------------|-------------------|------------------------|-------|
| ...                    | ...               | ...                    | Yes/No|

## Failures (if any)
- Commands, error info

## Performance Comparison (optional)
- Pre- and post-binding metrics (from user or monitoring)
```

---

## Terminology & Consistency

Use consistently: **key process (thread)**, **potential bottleneck analysis**, **core-binding strategy**, **implementation/verification**. Execute steps in order 1→2→3→4; do not skip.
