---
name: inference-core-binding-optimization
description: Collects business topology via external API, combines AI inference framework info for hotspot process identification and system state analysis, generates and applies CPU/NUMA core-binding strategy with verification. Use when the user mentions business topology, core binding, inference optimization, hotspot processes, taskset, numactl, or ANUMA inference optimization.
---

# Inference Core Binding Optimization

Implements the complete workflow of "**Collect Business Topology → Identify Key Business Processes/Threads → Fine-Grained Information Collection → Potential Bottleneck Analysis → Generate Core Binding Strategy → Implement Core Binding → Output Optimization Results**". Topology is obtained from external APIs (nodes, edges, attributes), framework information comes from dialogue or web pages, and core binding is executed and validated by the agent.

---

## When to Use

- When the user mentions business topology, core binding, inference optimization, hotspot processes (threads), taskset, numactl, or ANUMA inference optimization.
- When you need to identify hotspots in a process (thread) tree or relationship graph and generate/apply CPU/NUMA core-binding strategies accordingly.

---

## Prerequisites & Configuration

- **Environment**: Target is Linux; requires `taskset`, `numactl`, `npu-smi`, `curl`, and `jq` (for parsing API responses). Core binding and validation are executed on the target machine.

---

## Complete Workflow (Seven Steps)

| Step | Name | Main Output |
|------|------|------------|
| Step 1 | Collect Business Topology | Business topology (nodes, edges, attributes) |
| Step 2 | Identify Key Business Processes/Threads | List of key inference business processes (threads) |
| Step 3 | Fine-Grained Information Collection | Key information of processes (threads) |
| Step 4 | Potential Bottleneck Analysis | Potential bottleneck analysis report |
| Step 5 | Generate Core Binding Strategy | List of executable core binding commands |
| Step 6 | Implement Core Binding | Executed result and verification |
| Step 7 | Output Optimization Results | Optimization report (deliverable) |

---

### Step 1: Collect Business Topology

**Action**: Use `scripts/get_topology.py` to obtain topology info (default localhost port 19999 `/graph`, fallback to local `scripts/tmp.json` on failure).

**Output**: Current system's business topology (nodes, edges, attributes), for use in subsequent steps.

---

### Step 2: Identify Key Business Processes/Threads

**Input**: Business topology from Step 1 (nodes, edges, attributes) + "Extra AI Inference Framework Info".

**Framework Info Acquisition Methods (choose one or combine)**:
- **Plain Text Input**: Extract framework name, model name, QPS, known hotspot process (thread) names, role (inference main process/thread/preprocessing/helper), etc. from user dialogues.
- **Web Information Extraction**: When a user provides a URL, use MCP or available tools to extract page content, refine deployment/binding recommendations, and summarize important CPU/NUMA related info, formatting it as structured summaries.

<!-- **Supplementary Information**: Analysis of vLLM official documentation shows the following design for LLM Engine at process/thread level:
Key Component Process (Thread) Architecture
1. LLMEngine and AsyncLLMEngine:
   - LLMEngine is a synchronous interface, communicates with backend via EngineCoreClient
   - AsyncLLMEngine is for online services, uses AsyncMPClient
2. Worker Process Model:
   - "One process controls one accelerator device"
   - Each Worker is responsible for a GPU or other accelerator device
3. Inter-Process Communication:
   - Uses ZMQ (ZeroMQ) for messaging, ROUTE pattern -->

**Actions**:
1. Use nodes, edges, and attributes from the topology to identify **business processes (threads)** and **corresponding devices** related to inference.
2. Output the **list of inference business processes (threads)** using the "System State Analysis Report Template" below as input for Step 3.

**Output**: List of inference business processes (threads) (hotspot processes/threads).

**System State Analysis Report Template**:

```markdown
# System State Analysis Report

## List of Key Business Processes (Threads)
| PID | Process/Thread Name | Role/Basis |
|-----|--------------------|------------|
| ... | ...                | ...        |

```

---

### Step 3: Fine-Grained Information Collection

**Input**: List of inference business processes (threads) from Step 2.

**Action**: For the above processes (threads), collect fine-grained runtime info (CPU/NUMA affinity, resource consumption, communication patterns, etc.) and organize according to the template below.

**Output**: Key info on hotspot processes (threads), for use in Step 4 bottleneck analysis.

**Fine-Grained Information Report Template**:

```markdown

# Hotspot Processes (Threads) List
| PID | Process/Thread Name | Role/Basis | Details |
|-----|--------------------|------------|---------|
| ... | ...                | ...        | ...     |

```

---

### Step 4: Potential Bottleneck Analysis

**Input**: Hotspot processes (threads) and their key info from Step 3. For detailed input, actions, and outputs, see [bottleneck.md](bottleneck.md).

**Action**: Use read-only system commands to validate and summarize the status, analyzing potential bottlenecks in hotspot processes (threads), such as topology affinity, L3 contention, cross-NUMA communication, core binding concentration, or memory pressure within a single NUMA node. Output report using the template below.

**Output**: Potential bottleneck analysis report (markdown), for use in generating core-binding strategy in Step 5.

**Potential Bottleneck Analysis Report Template**:

```markdown
# Potential Bottleneck Analysis Report

## Bottleneck Summary
 (Topology affinity, Cache, Communication, Core binding distribution, Memory, etc.)

## Hotspot Processes (Threads) and Corresponding Bottlenecks
| PID | Process/Thread Name | Main Bottleneck/Basis |
|-----|--------------------|----------------------|
| ... | ...                | ...                  |
```

---

### Step 5: Generate Core Binding Strategy

**Input**: List of hotspot processes (threads) from Step 2 + potential bottleneck analysis report from Step 4.

**Action**: According to hotspot processes (threads) and bottleneck analysis, give per-key-process (thread) suggestions for CPU affinity (taskset) or NUMA binding (numactl); output an executable command list and execution order.

**Output**: Executable core-binding command list + applicable PID/process(thread) name + execution order and notes, for implementation in Step 6.

**Core Binding Strategy Output Template**:

```markdown
# Core Binding Strategy

## Running Processes (Threads)
| Process (Thread) / PID | Suggested Command |
|----------------------|-------------------|
| ...                  | taskset -cp <cpu_list> <pid> |

## Execution Order & Notes
...
```

---

### Step 6: Implement Core Binding

**Input**: Core-binding command list and execution order generated in Step 5.

**Actions**:
1. Execute generated commands **one by one** (for running processes/threads, use taskset/numactl).
2. **Verification**: For each bound process/thread, run `taskset -p <pid>` or check `Cpus_allowed`/`Mems_allowed` in `/proc/<pid>/status` to confirm compliance with the strategy.
3. If a command fails: record the failed command and error info, continue with remaining commands, and summarize failures in the Step 7 report.

**Output**: Executed command and verification results, for summary in Step 7.

---

### Step 7: Output Optimization Results

**Input**: Hotspot process (thread) list from Step 2, core binding strategy from Step 5, execution and verification results from Step 6.

**Actions**: Use the "Optimization Result Report Template" below to summarize pre-binding state, executed strategies, post-binding verification results, and any failures. If available, fill in the "Performance Comparison" section.

**Output**: Optimization result report (markdown), as the deliverable for this skill.

**Optimization Result Report Template**:

```markdown
# Inference Core Binding Optimization Results Report

## Before Core Binding
- Hotspot processes (threads) list: (same as Step 2)
- CPU/NUMA state summary: (if collected)

## Executed Core Binding Strategies
- Command list and execution results (success/failure)

## Post-Binding Verification
| Process (Thread) / PID | Expected CPU/NUMA | Actual (taskset/proc) | Match |
|------------------------|-------------------|-----------------------|-------|
| ...                    | ...               | ...                   | Yes/No|

## Failures (if any)
- Commands, error info

## Performance Comparison (optional)
- Pre- and post-binding metrics (provided by user or monitoring)
```

---

## Terminology & Consistency

Throughout the document, consistently use: **business topology**, **hotspot processes (threads)**, **potential bottleneck analysis**, **core binding strategy**, **implementation/verification**. Align with ANUMA’s "A+K resource affinity isolation optimization" terminology. Inputs and outputs between steps must connect as specified above, do not skip or reorder steps.
