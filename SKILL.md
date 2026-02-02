---
name: inference-core-binding-optimization
description: Collects business topology via external API, combines AI inference framework info for hotspot process identification and system state analysis, generates and applies CPU/NUMA core-binding strategy with verification. Use when the user mentions business topology, core binding, inference optimization, hotspot processes, taskset, numactl, or ANUMA inference optimization.
---

# Inference Core Binding Optimization

Implements the full workflow: "Collect Business Topology → Hotspot and State Analysis → Generate Core Binding Strategy → Apply Binding → Output Optimization Results." Topology comes from an external API (nodes, edges, attributes), framework information from conversation or web content, and binding is executed and verified by the agent.

See [reference.md](reference.md) for detailed API specifications, binding commands, and report structures.

---

## When to Use

- When the user mentions business topology, core binding, inference optimization, hotspot processes, taskset, numactl, or ANUMA inference optimization.
- When hotspot identification and CPU/NUMA core-binding strategy generation/application are needed based on the process tree and business topology graph.

---

## Prerequisites & Configuration

- **Topology API**: Base URL and authentication (such as Bearer token or API Key) should be provided by the user in the conversation, or read from environment variables (such as `ANUMA_TOPOLOGY_API_URL`, `ANUMA_TOPOLOGY_API_KEY`). If the API response format differs from the node/edge/attribute template in the reference, users should provide field mapping details.
- **Environment**: Target is Linux with NPU machine; requires `taskset`, `numactl`, `curl`, and `jq` (for API response parsing). Binding and verification actions are executed on the target machine.

---

## Five-Step Workflow

### Step 1: Collect System Business Topology

**Input**: Topology API base URL and authentication method (via conversation or environment/config).

**Actions**:
1. Call the external API to retrieve the process tree and business topology graph (GET or POST according to actual API).
2. Parse the response into three sections: **nodes**, **edges**, and **attributes**. Nodes represent processes/entities (must include id, optional pid, name, type); edges are relationships (source, target, optional type); attributes are graph-level or node-level metadata.
3. Store the structured topology as a local JSON file or in memory for use in Step 2.

**Output**: Structured topology data (nodes, edges, attributes). If API field names differ from the reference example, provide explicit mapping.

---

### Step 2: Hotspot Identification & System State Analysis Report

**Input**: Step 1 topology data + Additional "AI Inference Framework Info".

**Ways to obtain framework info (choose one or combine):**
- **Free-form text input**: Extract framework name, model name, QPS, known hotspot process names, roles (inference main process, preprocessing, auxiliary, etc.) from the conversation.
- **Web page capture**: If a user provides a URL, use MCP or suitable tools to fetch the web content, extract critical information about inference deployment, binding suggestions, recommended CPU/NUMA configurations, and organize as a structured summary.

**Actions**:
1. Combine nodes, edges, and attributes from the topology to identify **business hotspot processes** related to inference (e.g., framework main process, high-CPU processes, key service processes).
2. Use read-only system commands for basic state validation and summary: e.g., `lscpu` (CPU/NUMA topology), `top -bn1` or `ps` (process CPU usage), `cat /proc/loadavg` (system load), and `numactl -H` (if necessary). Combine these results with topology and framework info.
3. Output a **hotspot process list** and **system state analysis report** using the template below.

**Output**: Hotspot process list + system state analysis report (markdown).

**System State Analysis Report Template**:

```markdown
# System State Analysis Report

## Business Hotspot Process List
| PID | Process Name | Role/Reason |
|-----|-------------|-------------|
| ... | ...         | ...         |

## System State Summary
- Number of CPUs / NUMA nodes: (from lscpu)
- Current load/key processes CPU usage: (from top/loadavg)
- Brief conclusions, combining topology and framework information
```

---

### Step 3: Core Binding Strategy Generation

**Input**: Hotspot process list & system state analysis report from Step 2.

**Actions**: Based on hotspot processes, CPU/NUMA topology, and inference workload characteristics, produce CPU affinity (taskset) or NUMA binding (numactl) recommendations for each key process. Differentiate between inference main process, data/preprocessing process, auxiliary process, and give isolation/affinity suggestions. Output an executable command list with execution order; for yet-to-be-started processes, provide startup command templates with taskset/numactl.

**Output**: List of executable binding commands + matching PIDs/process names + execution order/notes.

**Core Binding Strategy Output Template**:

```markdown
# Core Binding Strategy

## Running Processes
| Process/PID | Recommended Command |
|-------------|--------------------|
| ...         | taskset -cp <cpu_list> <pid> |

## Not Yet Started Processes (Startup Command Template)
`taskset -c <cpu_list> <command>` or `numactl -N <n> -m <n> <command>`

## Execution Order & Notes
...
```

---

### Step 4: Strategy Application

**Actions**:
1. Execute the commands generated in Step 3 **one by one** (taskset for running processes; for unstarted processes, execute using the startup template manually or via script).
2. **Verification**: For processes set with new affinity, run `taskset -p <pid>` or inspect `Cpus_allowed`/`Mems_allowed` in `/proc/<pid>/status` to confirm alignment with the strategy.
3. If any command fails: record the failed command and the error message, continue with the rest, and summarize failures in the Step 5 report.

---

### Step 5: Output Optimized Results

**Actions**: Use the following "Optimization Results Report Template" to summarize the pre-binding state, applied strategy, post-binding verification, and any failures. If pre/post binding performance metrics are available, fill in the "Performance Comparison" section.

**Output**: Optimization results report (markdown) as the deliverable for this skill run.

**Optimization Results Report Template**:

```markdown
# Inference Core Binding Optimization Result Report

## Before Binding
- Hotspot process list: (same as Step 2)
- CPU/NUMA state summary: (if available)

## Applied Core Binding Strategy
- Command list and execution status (success/failure)

## Post-Binding Verification
| Process/PID | Expected CPU/NUMA | Actual (taskset/proc) | Match?   |
|-------------|-------------------|-----------------------|----------|
| ...         | ...               | ...                   | Yes/No   |

## Failures (if any)
- Command and error messages

## Performance Comparison (optional)
- Before/After binding key metrics (provided by user or monitoring)
```

---

## Terms and Consistency

Throughout the document, use these terms consistently: **business topology**, **hotspot process**, **core binding strategy**, **apply/verify**. Aligns with ANUMA's "A+K Resource Affinity Isolation Optimization" terminology.

---

## Further Extensions

- Add scripts under `scripts/` to wrap topology API calls and parsing (see reference.md).
- For strategy rollback, save the original affinity settings before applying binding, and specify rollback command standards in the reference.
