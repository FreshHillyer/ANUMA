---
name: inference-core-binding-optimization
description: Analyze potential bottlenecks, generate core binding strategies, and implement binding for user-specified critical PIDs/TIDs and their roles. Applicable to core binding, inference optimization, taskset, numactl, and ANUMA.
---

# Inference Core Binding Optimization (Simplified)

Given a set of **critical PIDs/TIDs and their respective key roles** provided by the user, the Agent performs: **Potential Bottleneck Analysis → Core Binding Strategy Generation → Core Binding Implementation**.

---

## When to Use

- The user mentions core binding, inference optimization, hotspot processes (threads), taskset, numactl, or ANUMA.
- The user can provide critical process/thread PIDs (or TIDs) along with a description of their roles and wishes to directly perform bottleneck analysis and core binding.

---

## Prerequisites & Setup

- **Environment**: Target must be Linux; requires `taskset`, `numactl`, `npu-smi`, and `jq`. Core binding and verification must be performed on the target machine.
- **Data Collection Script**: `scripts/collect_bottleneck_info.py` (Call once with all **tids**; it only focuses on the specified threads; outputs JSON or `--md` summary; pid is automatically resolved from tid within the script).

---

## Four-Step Workflow

| Step | Name                           | Main Output                    |
|------|--------------------------------|--------------------------------|
| Step 1 | Input Key PID/TID & Role      | Key process (thread) list (with roles) |
| Step 2 | Potential Bottleneck Analysis | Bottleneck analysis report     |
| Step 3 | Core Binding Strategy         | Executable core binding command list   |
| Step 4 | Core Binding Implementation   | Execution results & verification report |

---

### Step 1: Input Key PID/TID and Role

**Input**: Provided by the user.

**Requirement**: The user supplies several key **PIDs** (or **TIDs** to be core bound), and briefly describes each one's **key role** (e.g., main inference process, worker, operator dispatch thread, etc.).

**Action**: Collate the user input into a "key process (thread) list" for use in the following steps.

**Output Template**:

```markdown
## Key Process (Thread) List
| PID/TID | Name/Role    | Key Role      |
|---------|--------------|---------------|
| ...     | ...          | ...           |
```

---

### Step 2: Potential Bottleneck Analysis

**Input**: The key process (thread) list from Step 1 (must include all **tids** to be analyzed).

**Action**:
1. **Collection**: Call `scripts/collect_bottleneck_info.py <tid> [tid ...] [--md]` once to obtain CPU affinity, allowed CPUs, current CPU/NUMA, and resource usage for these key threads, as well as a global summary. Do not use system data collection commands.
2. **Analysis**: Based on the summary, analyze potential bottlenecks (topological affinity, L3 cache contention, cross-NUMA communication, binding concentration, single NUMA memory pressure, etc.), and output a report according to the template below.
**Analysis Points** (see [bottleneck.md](bottleneck.md)): Topological affinity, LLC contention, cross-NUMA communication, binding over-concentration, single-NUMA memory pressure, etc.

**Output**: Potential bottleneck analysis report (markdown) for Step 3 strategy generation.

**Bottleneck Analysis Report Template**:

```markdown
# Potential Bottleneck Analysis Report

## Bottleneck Summary
(Topological affinity, cache, communication, binding distribution, memory, etc.)

## Hot Processes (Threads) and Matching Bottlenecks
| PID | Process (Thread) Name/Role | Main Bottleneck/Evidence         |
|-----|----------------------------|----------------------------------|
| ... | ...                        | ...                              |
```

---

### Step 3: Core Binding Strategy Generation

**Input**: Step 1 key process (thread) list + Step 2 bottleneck analysis report.

**Action**: Based on the bottleneck analysis, for each critical **PID (or TID)**, suggest CPU affinity (taskset) or NUMA binding (numactl), outputting an **executable command list**, recommended execution order, and notes.

**Empirical Summaries**
   - Operator dispatch threads should **prefer NPU affinity**.
   - Distribute topology as **physically symmetrically as possible**; the slowest worker determines max latency, so balance workers as evenly as possible.
   - Operator dispatch threads should **keep NUMA cache exclusive** when possible; allocate as much cache as reasonable to them, migrating others to other NUMAs as resources allow.
   - Since rules may conflict or require tradeoffs, if the optimal configuration is unclear (e.g., same-NUMA improves affinity but increases cache conflicts), pick one strategy and output what you believe is the best approach.

**Output**: Executable core binding command list for Step 4 execution.

**Core Binding Strategy Output Template**:

```markdown
# Core Binding Strategy

Strategy 1: Focus on Affinity Distribution
| Process (Thread)/PID | Suggested Command                        |
|----------------------|------------------------------------------|
| ...                  | taskset -cp <cpu_list> <pid>             |
| ...                  | migratepages <pid> <from-nodes> <to-nodes> |

## Save the final script as `bindcore.sh` under the `scripts` directory
...
```

---

### Step 4: Core Binding Implementation

**Input**: The command list and execution order generated in Step 3; ask user whether to proceed.

**Action**:
1. Execute the core binding commands using `bindcore.sh` (apply taskset or numactl to running processes/threads).
2. **Verification**: For bound processes/threads, run `taskset -p <pid>` or inspect `Cpus_allowed`/`Mems_allowed` fields in `/proc/<pid>/status` to confirm correctness.
3. If any command fails: record the failed command and error, proceed with the rest; summarize failures in the final report.

**Output**: Execution and verification report (can be merged with the "Optimization Result Report").

**Optimization Result Report Template**:

```markdown
# Inference Core Binding Optimization Result Report

## Key Processes (Threads) and Pre-Binding Status
- List: (Same as Step 1)
- CPU/NUMA Summary: (From Step 2 data collection)

## Executed Core Binding Strategy
- Command list and execution results (success/failure)

## Post-Binding Verification
| Process (Thread)/PID | Expected CPU/NUMA | Actual (taskset/proc) | Consistent? |
|----------------------|-------------------|-----------------------|-------------|
| ...                  | ...               | ...                   | Yes/No      |

## Failures (if any)
- Command, error message

## Performance Comparison (optional)
- Before/after metrics (provided by user or monitoring)
```

---

## Terminology & Consistency

Enforce the use of: **key process (thread)**, **potential bottleneck analysis**, **core binding strategy**, **implementation/verification**. Follow steps 1→2→3→4 sequentially with no skipping steps.