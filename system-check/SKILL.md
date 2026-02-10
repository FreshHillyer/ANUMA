---
name: system-check
description: Linux system performance troubleshooting based on USE method (Utilization, Saturation, Errors). Guides from 60-second overview to deep-dive on CPU, memory, disk IO, and network. Use when diagnosing slow response, high load, OOM kills, or network packet loss on Linux servers (CentOS/Ubuntu).
---

# Linux 系统性能排查实战

基于 Brendan Gregg 的 **USE 方法论**（Utilization 利用率 / Saturation 饱和度 / Errors 错误数），从 CPU、内存、磁盘 IO、网络四个维度做分层排查。适用于线上服务变慢、load 飙高、OOM、网络丢包等场景。

---

## 概述

**USE 三要素**：对每类资源依次看——利用率（忙的比例）、饱和度（排队程度）、错误数。  
**四维度**：CPU、内存、磁盘 IO、网络。  
**环境**：CentOS 7+ / Ubuntu 20.04+ / OpenEuler，需 sysstat、perf、可选 bcc-tools、dstat。详见 [reference/preparation.md](reference/preparation.md)。

---

## 核心流程（决策树）

```mermaid
flowchart LR
  subgraph overview [60秒概览]
    A[uptime] --> B[top 多次]
    B --> C[vmstat]
    C --> D[判断瓶颈]
  end
  D --> E[CPU]
  D --> F[内存]
  D --> G[磁盘IO]
  D --> H[网络]
  E --> E1[reference/cpu]
  F --> F1[reference/memory]
  G --> G1[reference/disk]
  H --> H1[reference/network]
```

1. **第一步：60 秒快速诊断**  
   执行 uptime → top 多次（避免单次）→ vmstat 1 10 → 可选 dstat。根据多屏趋势判断瓶颈方向。  
   详细命令与解读见 [reference/overview.md](reference/overview.md)。

2. **第二步：按瓶颈深入**  
   - **CPU**（us+sy 高、wa 低、r 大）→ [reference/cpu.md](reference/cpu.md)  
   - **内存**（swap 增长、available 低、OOM）→ [reference/memory.md](reference/memory.md)  
   - **磁盘 IO**（%wa 高、vmstat b 列持续 >0、IO 超时）→ [reference/disk.md](reference/disk.md)  
   - **网络**（超时、丢包、带宽打满）→ [reference/network.md](reference/network.md)

---

## 输出结论模板

### 60 秒概览结论

结论需基于 60 秒内多次/多屏采样，而非单次瞬时值。

```markdown
## 60 秒概览结论
- **负载趋势**：上升 / 下降 / 平稳（uptime 1/5/15min）
- **疑似瓶颈**：CPU / IO / 内存 / 网络（结合 top 多屏、vmstat 多屏是否持续异常）
- **需跟进**：如 zombie、高 wa、高 cs、swap 使用等
```

### 深入排查结论

完成某一维度深入后，可简要写出：根因（如某进程/某配置）、证据（关键命令输出）、已做/建议操作（如调参、加索引、错峰）。

---

## 引用列表（Reference）

| 用途 | 文件 |
|------|------|
| 60 秒快速诊断（uptime/top/vmstat/dstat） | [reference/overview.md](reference/overview.md) |
| CPU 深入（mpstat/pidstat/perf/火焰图/上下文切换） | [reference/cpu.md](reference/cpu.md) |
| 内存深入（free/meminfo/slabtop/smem/OOM） | [reference/memory.md](reference/memory.md) |
| 磁盘 IO 深入（iostat/iotop/blktrace/文件系统） | [reference/disk.md](reference/disk.md) |
| 网络深入（ss/sar/nstat/tcpdump/ethtool） | [reference/network.md](reference/network.md) |
| 实战案例（Java CPU/MySQL IO/load 高/网络丢包） | [reference/cases.md](reference/cases.md) |
| 命令速查、CPU/进程状态术语、内核参数表 | [reference/appendix.md](reference/appendix.md) |

----

## 脚本目录

脚本位于本 skill 的 `scripts/` 目录下：

- **perf_snapshot.sh** — 一键收集系统性能快照
- **perf_monitor.sh** — 持续采集性能数据（问题复现窗口期使用）
- **collect_baseline.sh** — 采集性能基线（建议每周执行）

### perf_snapshot.sh — 一键快照

**用法：** `sudo bash scripts/perf_snapshot.sh [输出目录]`  
默认输出目录：`/tmp/perf_snapshot_YYYYMMDD_HHMMSS`。
**采集内容：** 基础信息（uname/uptime/hostname）、CPU（top/mpstat/pidstat）、内存（free/meminfo/slabtop/smem）、磁盘 IO（iostat/pidstat/df）、网络（ss/nstat）、vmstat、dmesg、进程列表、近期日志。最后打包为 `.tar.gz`。

### perf_monitor.sh — 持续监控

**用法：** `sudo bash scripts/perf_monitor.sh [采样间隔秒数] [持续时间秒数]`  
默认：每 5 秒采样一次，持续 3600 秒（1 小时）。输出 CSV 到 `/tmp/perf_monitor_*.csv`。
**字段：** timestamp, load1/5/15, cpu_us/sy/wa/st, mem_used_pct, swap_used_mb, disk_util, net_rx/tx_kb, tcp_estab/tw, context_switch, interrupts。适合在问题复现窗口期持续记录，便于事后对比。

### collect_baseline.sh — 性能基线

**用法：** `sudo bash scripts/collect_baseline.sh`  
输出目录：`/opt/perf_baseline/baseline_YYYYMMDD`。建议每周执行一次，保留最近 4 周；脚本会清理 30 天前的基线。
**采集内容：** 5 分钟内的 vmstat、iostat、mpstat、sar 网络、pidstat，以及 free、df、ss、meminfo、sysctl 快照。在系统正常时建立基线，出问题时对比基线快速发现异常。
