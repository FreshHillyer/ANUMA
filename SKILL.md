---
name: inference-core-binding-optimization
description: Collects business topology via external API, combines AI inference framework info for hotspot process identification and system state analysis, generates and applies CPU/NUMA core-binding strategy with verification. Use when the user mentions business topology, core binding, inference optimization, hotspot processes, taskset, numactl, or ANUMA inference optimization.
---

# Inference Core Binding Optimization

Implements the complete workflow of "collect business topology → perform hotspot and state analysis → generate core binding strategy → execute binding → output optimization results". The topology comes from an external API (nodes, edges, attributes), framework information from conversations or web pages, and binding is executed and validated by the agent.

<!-- For detailed API specifications, binding commands, and report structure, see [reference.md](reference.md). -->

---

## When to Use

- User mentions business topology, core binding, inference optimization, hotspot processes (threads), taskset, numactl, or ANUMA inference optimization.
- When it is necessary to identify hotspots and generate/execute CPU/NUMA core binding strategies based on the process (thread) tree and relationship graph.

---

## Prerequisites & Setup

<!-- - **Topology API**: base URL and authentication (such as Bearer token, API Key) are provided by the user in the dialogue, or read from environment variables (such as `ANUMA_TOPOLOGY_API_URL`, `ANUMA_TOPOLOGY_API_KEY`). If the API return format differs from the reference examples, the user should provide mappings. -->
- **Environment**: Target is Linux; requires `taskset`, `numactl`, `npu-smi`, `curl`, and `jq` (for parsing API responses). Core binding and validation are performed on the target machine.

---

## Five-Step Workflow

### Step 1: Collect System Business Topology

<!-- **Input**: Base URL of topology API, authentication (provided via dialogue or env/config).

**Actions**:
1. Call the external API to get process (thread) tree and relationship graph (GET or POST as per actual API).
2. Parse the response into **nodes, edges, and attributes**: nodes are processes (threads)/entities (must include id, optionally pid, name, type); edges represent relationships (source, target, optionally type); attributes contain graph-level or node-level additional info.
3. Save the structured topology as local JSON or retain in context for Step 2.

**Output**: Structured topology data (nodes, edges, attributes). If the API field names differ from the reference, provide field mapping and explanation. -->

**Action:** Use `scripts/get_topology.py` to read the topology information.

**Output:** Comprehensive topology information

---

### Step 2: Identify Relevant Inference Hotspot Processes (Threads)

**Input:** Topology data from Step 1 + "additional AI inference framework info".

**Ways to obtain framework info (choose one or combine both):**
- **Plain text input:** Extract from user dialogue such as framework name, model name, QPS, known hotspot process (thread) names, roles (inference main process, thread/pre-processing/auxiliary), etc.
- **Web scraping:** If the user provides a URL, use MCP or available tools to fetch the page content, extract key information relevant to inference deployment, core binding suggestions, and recommended CPU/NUMA, and organize it into a structured summary.

**Additional info:** Based on official vLLM docs, the LLM Engine’s process (thread) architecture at the system level is as follows:
Key component process (thread) architecture:
1. LLMEngine and AsyncLLMEngine:
   - LLMEngine is a synchronous interface, communicating with the backend via EngineCoreClient
   - AsyncLLMEngine is an asynchronous interface, designed for online service, using AsyncMPClient
2. Worker process model:
   - Uses "one process controls one accelerator device" model
   - Each Worker is responsible for one GPU or other accelerator device
3. Inter-process communication mechanism:
   - Uses ZMQ (ZeroMQ) to transmit messages, using ROUTE

**Actions:**
1. Combine nodes, edges, and attributes in the topology to identify **business processes (threads)** and **related devices** relevant to inference.
2. Output the **list of inference business processes (threads)** using the "System State Analysis Report Template" below.

**Output:** List of hotspot processes (threads).

**System State Analysis Report Template:**

```markdown
# System State Analysis Report

## Business Hotspot Process (Thread) List
| PID | Process (Thread) Name | Role/Basis |
|-----|----------------------|------------|
| ... | ...                  | ...        |

```

---

### Step 3: System Bottleneck Analysis

**Input:** The key inference topology from Step 2.

**Actions:**
1. Use read-only system commands to verify and summarize **system state**:
   - `npu-smi info -t topo` to view NPU card and NUMA topology affinity
   - `lscpu` (CPU/NUMA topology) to view system resource topology
   - `top -bn1` or `ps` (process (thread) CPU usage), `cat /proc/loadavg` (system load)
   - `perf` to collect LLC-load/LLC-load-misses
   - `taskset -p` to check CPU affinity for specific processes (threads)
   - Any other information you deem relevant to performance

2. Analyze the **current business hotspot process (thread) info**, focusing on potential bottlenecks including (but not limited to):
   - Topology affinity misallocation causing reduced operator dispatch speed
   - Excessive L3 cache contention leading to reduced memory access speed and too much inter-process/thread communication
   - Major inter-process (thread) communication occurring between physically distant deployments (cross-P), reducing communication speed
   - Over-concentration of bound threads on a few CPUs, causing high CPU usage/competition and reduced speed
   - Excessive memory usage within a single NUMA node, leading to frequent memory swapping and degraded access speed

**Output:** Hotspot process (thread) list + potential bottleneck analysis report (markdown).

**Important notes:**
1. In multi-worker parallel computing, the slowest worker determines overall latency.
2. LLC cache misses have a major impact on memory access latency, and operator dispatch delay is extremely sensitive to the corresponding thread.
3. Operator dispatch threads are highly sensitive to NPU affinity; affinity deployment improves dispatch speed.
4. Thread-level binding enables better use of L1/L2 cache.

**System State Analysis Report Template:**

```markdown
# System State Analysis Report

## Business Hotspot Process (Thread) List
| PID | Process (Thread) Name | Role/Basis | Details |
|-----|----------------------|------------|---------|
| ... | ...                  | ...        |         |

## Potential Bottleneck Analysis Report
```

---

### Step 4: Generate Core-Binding Strategy

**Input:** Hotspot process (thread) list and system state analysis report from Step 2.

**Action:** Based on the hotspot processes (threads) and potential bottlenecks, give CPU affinity (`taskset`) or NUMA binding (`numactl`) recommendations for each key **thread**. Output an executable command list and describe the execution order and key notes.

**Output:** Executable core-binding command list + applicable PID/process (thread) names + execution order and notes.

**Core-Binding Strategy Output Template:**

```markdown
# Core-Binding Strategy

## Running Processes (Threads)
| Process (Thread)/PID | Suggested Command |
|----------------------|------------------|
| ...                  | taskset -cp <cpu_list> <pid> |

## Execution Order and Notes
...
```

---

### Step 5: Implement Core-Binding Strategy

**Actions:**
1. Execute the commands generated in Step 3 **one by one** (use `taskset` for running processes/threads).
2. **Verification:** For processes/threads that have been set, execute `taskset -p <pid>` or check `/proc/<pid>/status` for `Cpus_allowed`/`Mems_allowed` to ensure they match the strategy.
3. If a command fails: record the failed command and error message, continue with remaining commands, and summarize failures in the Step 5 report.

---

### Step 6: Output Post-Optimization Results

**Action:** Use the "Optimization Result Report Template" below to summarize the pre-binding state, executed strategy, post-binding verification, and failures; if available, include a "Performance Comparison" section for before-and-after metrics.

**Output:** Optimization result report (markdown) as the output deliverable for this skill.

**Optimization Result Report Template:**

```markdown
# Inference Core-Binding Optimization Result Report

## Before Binding
- Hotspot process (thread) list: (same as Step 2)
- CPU/NUMA state summary: (if available)

## Executed Core-Binding Strategy
- List of commands and results (success/failure)

## Post-Binding Verification
| Process (Thread)/PID | Expected CPU/NUMA | Actual (taskset/proc) | Match? |
|----------------------|-------------------|----------------------|--------|
| ...                  | ...               | ...                  | Y/N    |

## Failures (if any)
- Command, error message

## Performance Comparison (optional)
- Metrics before and after binding (as provided by user or monitoring)
```

---

## Terminology & Consistency

Use throughout: **business topology**, **hotspot process (thread)**, **core-binding strategy**, **execution/verification**. Align with ANUMA's terminology "A+K resource affinity and isolation optimization".

---

## Possible Extensions

- Add scripts under `scripts/` to encapsulate topology API calls and parsing (see reference.md).
- If rollback is needed, save the original affinity info before applying binding, and add rollback command specifications in the reference.
