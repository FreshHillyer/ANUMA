# Interference Types and Mitigation Reference

This document defines interference types, identification criteria, and mitigation strategies, to be used for reference in Phase 3/Phase 4 of the workflow.

---

## 1. CPU Interference

**Definition:** Competition for scheduling time on the same physical core or set of CPUs with key processes, resulting in insufficient CPU allocation for critical workloads.

**Localized CPU pressure (key core) — do not rely on system averages:**

- **Average CPU pressure (e.g. loadavg/n_cpus, system-wide %idle) can mask severe interference.** If only the CPU(s) where the key inference thread runs are under heavy load while the rest of the system is idle, system-wide load_per_core and avg_idle may still look “low” — but the key thread suffers real contention.
- **Always identify the key thread’s CPU(s):** From key process/thread info (e.g. `task_current_cpu`, `psr` in collect_system_info / collect_interference output). Pressure on **those specific CPUs** is what matters for CPU interference.
- **Evidence of interference on the key CPU:** Candidates with the same `psr` as the key thread, or with `Cpus_allowed` overlapping the key CPU(s), and with non-trivial %cpu or high nonvoluntary context switches. If per-CPU utilization is available, high utilization on the key CPU itself is strong evidence even when system average is low.

**Identification Criteria:**
- The candidate process shares the same `psr` (currently running CPU) or has overlapping `Cpus_allowed` with the key process.
- The candidate process reports high `%cpu` usage.
- The candidate shows a high number of **nonvoluntary context switches** (`nonvoluntary_ctxt_switches` in `/proc/<pid>/status`), indicating frequent preemption, which can introduce scheduling jitter when competing on the same core.
- **Key-CPU check:** Key thread’s current CPU(s) are known; candidate runs on or is allowed on those CPU(s). Treat as interferer when the key CPU is under real contention (e.g. multiple runnable threads on that core, or per-CPU util high on that core), even if system-wide load or idle looks benign.

**Mitigation Strategies:**
- **Migration:** Use `taskset -cp <remote_core_list> <interferer_pid>` to bind the interfering process to cores distant from the key process (e.g., if the key process is on CPUs 60–70, migrate interference to CPUs 50–59).
- **Limitation:** Use `renice -n 19 -p <pid>`, or configure cgroup `cpu.max` / `cpuset.cpus` settings to exclude critical cores.

---

## 2. Cache Interference

**Definition:** Sharing of L3/LLC or the same NUMA node with key processes, resulting in high cache usage, increased cache miss rates for the key processes, and higher memory access latency.

**Identification Criteria:**
- The candidate and key process reside on the same NUMA node (or within the same LLC domain).
- The candidate exhibits high LLC usage (measured by performance counters such as perf LLC), or high memory access volume (from numastat and similar tools).

**Mitigation Strategies:**
- **Migration:** Use `taskset -cp <remote_core> <pid>` to move the interferer to a different NUMA node or LLC domain.
- **Optional:** Use `migratepages <pid> <from_nodes> <to_nodes>` to migrate the memory region of the interferer away, alleviating bandwidth contention within the same node.

---

## 3. Memory Bandwidth Interference

**Definition:** Processes with high memory bandwidth usage increase overall bus/NUMA bandwidth consumption, slowing down memory access for the key process.

**Identification Criteria:**
- Co-location on the same NUMA node as the key process, with the candidate process showing notably high memory bandwidth or access rate (if data is available from perf/PMU or numastat).

**Mitigation Strategies:**
- **Migration:** Move the interfering process to a distant NUMA node (using taskset and, optionally, migratepages).
- **Limitation:** If supported by the kernel, apply memory cgroup to limit bandwidth or memory usage.

---

## 4. Network Interference

**Definition:** Contention for the same NIC or protocol stack, resulting in increased network latency or packet loss for key processes.

**Identification Criteria:**
- High network traffic by the candidate process (as indicated by tools such as nethogs, ss, `/proc/<pid>/net`, etc).
- More likely to cause interference if the candidate shares the same host, core, or NIC as the key process.

**Mitigation Strategies:**
- **Migration:** Relocate network-intensive processes to different cores, reducing protocol stack contention with key processes.
- **Limitation:** Apply bandwidth limiting via `tc`; lower process priority using cgroups `net_prio` if available.

---

## 5. HCCS/Interconnect Bandwidth Interference

**Definition:** Occupation of interconnect bandwidth (PCIe, HCCS, etc.) between NPU/GPU and CPU by other processes, degrading communication performance for critical inference workloads.

**Identification Criteria:**
- High load processes sharing the same NPU or PCIe pathway as the key workload.
- Observations of NPU-SMI bandwidth, PCIe utilization, etc. (if available in the environment).

**Mitigation Strategies:**
- **Migration:** Relocate the interfering process away from cores and NUMA nodes with strong affinity to NPU/GPU.
- **Limitation:** Lower CPU or scheduling priority of interfering processes (using nice/cgroups).

---

## 6. Disk I/O Interference

**Definition:** Competition for disk bandwidth during model reading or swap activity when high I/O workload processes are present.

**Identification Criteria:**
- High I/O levels reflected in `/proc/<pid>/io` (read_bytes, write_bytes), or as reported by iotop, etc.

**Mitigation Strategies:**
- **Limitation:** Use `ionice -c 3 -p <pid>` for idle class priority; apply cgroup `blkio` throttling if available.
- **Migration:** Move high-I/O processes to different cores to reduce combined CPU and I/O competition.

---

## 7. NUMA Remote Access Interference

**Definition:** Interfering processes causing cross-NUMA traffic or degraded memory locality, indirectly impacting key process performance.

**Identification Criteria:**
- numastat indicates the candidate process has significant cross-node allocation, or its NUMA preferences diverge considerably from key processes while consuming significant memory.

**Mitigation Strategies:**
- **Migration:** Use `migratepages` or `taskset` to co-locate the memory and compute of the interferer within the same NUMA node, or move it away from the key process’s NUMA node.

---

## Strategy Generation Recommendations

1. **Prioritize migration, then limitation:** Prefer using taskset/migratepages to relocate interferers first; only then apply nice/ionice/cgroups to restrict them.
2. **Do not operate on key processes:** Always exclude critical process PIDs when devising strategies or during data collection (using the `--exclude-pid` option).
3. **User confirmation required before execution:** As mitigation scripts use tools like taskset, migratepages, and cgroups requiring root or appropriate capabilities, user approval is mandatory prior to execution.
