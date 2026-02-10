---
name: fast-check
description: Performs a 60-second global overview on a problematic Linux server to identify bottleneck direction (CPU, IO, memory, load trend). Based on Brendan Gregg / Netflix approach. Use when troubleshooting server load, performance issues, or when given a "problem" server to diagnose.
---

# 60 秒快速诊断（全局概览）

拿到一台「有问题」的服务器时，用**约 60 秒做持续观测**，确定瓶颈方向。**单次瞬时采样容易受抖动影响，结论要以一段时间内的多次采样为准。**

---

## 观测节奏（约 60 秒内）

| 阶段 | 动作 | 说明 |
|------|------|------|
| 0s | uptime | 一次即可，看 1/5/15 分钟趋势 |
| 0–10s | vmstat 1 10 | 每秒一屏，共 10 次，看 r/b/wa 是否**持续**异常 |
| 约 10s、20s、30s | top 多次 | **避免只跑一次**，至少 2～3 次间隔数秒，看 CPU/任务是否持续高 |
| 可选 | dstat 5 | 每 5s 一屏，观察多屏趋势 |

---

## 1. uptime — 看 load average 趋势

```bash
uptime
```

**示例输出：**
```
14:23:15 up 45 days,  3:12,  2 users,  load average: 28.53, 18.74, 12.01
```

**解读要点：**
- 三个值依次为 **1 分钟、5 分钟、15 分钟** 平均负载
- **1min > 5min > 15min**：负载在上升，问题正在发生
- **1min < 5min < 15min**：负载在下降，问题可能已缓解
- 绝对值要和 **CPU 核数** 对比：8 核机器 load 8 ≈ 满载，load 28 表示严重过载
- load 包含 **D 状态（不可中断睡眠）** 进程，load 高不一定是 CPU 忙，可能是 **IO 等待**

---

## 2. top — 全局资源概览（必须多次采样）

**单次 `top -bn1` 是瞬时值，易有偶然误差。** 应在 60 秒窗口内采多屏，看指标是否**持续**异常。

**方式 A：间隔采样 3 次（约 30 秒，每 10 秒一屏）**
```bash
for i in 1 2 3; do echo "=== sample $i ==="; top -bn1 | head -20; sleep 10; done
```

**方式 B：短周期连续 5 屏（约 15 秒，每 3 秒一屏）**
```bash
top -b -d 3 -n 5 | head -120
```

解读时对比多屏：若 us/wa/zombie 等**多屏都高**才判定为持续瓶颈，单屏尖峰可记为「偶发需再观察」。

**重点关注：**

| 指标 | 含义 | 告警信号 |
|------|------|----------|
| **us** | 用户态 CPU | 持续 > 80% → 应用层 CPU 密集 |
| **sy** | 内核态 CPU | 持续 > 20% → 系统调用频繁或锁竞争 |
| **wa** | IO 等待 | > 5% → 存在 IO 瓶颈 |
| **st** | 虚拟机被宿主机偷走的 CPU | > 5% → 宿主机超卖严重 |
| **si** | 软中断 | 偏高多为网络包处理 |
| **zombie** | 僵尸进程数 | > 0 需排查父进程 |

**示例片段：**
```
Tasks: 312 total, 3 running, 308 sleeping, 0 stopped, 1 zombie
%Cpu(s): 72.3 us, 12.1 sy,  0.0 ni,  8.2 id,  5.8 wa,  0.0 hi,  1.6 si,  0.0 st
MiB Mem :  15921.4 total,  312.8 free,  12847.2 used,  2761.4 buff/cache
MiB Swap:   4096.0 total,  2048.0 free,  2048.0 used.  2156.3 avail Mem
```

---

## 3. vmstat — 系统级持续采样

```bash
vmstat 1 10
```

每秒输出一屏，共 10 屏（约 10 秒）。**看多屏趋势**：r、b、wa、si/so 是否**多屏持续**偏高，避免单屏偶然值下结论。

**关键列：**

| 列 | 含义 | 告警信号 |
|----|------|----------|
| **r** | 运行队列长度 | > CPU 核数 → CPU 饱和 |
| **b** | 不可中断睡眠进程数（多为 IO 等待） | 持续 > 0 → IO 瓶颈 |
| **si / so** | swap in / out | 持续 > 0 → 内存不足，在用 swap |
| **bi / bo** | 块设备读写（KB/s） | — |
| **in** | 中断数/秒 | — |
| **cs** | 上下文切换数/秒 | 实测 > 10 万/秒需关注 |
| **wa** | IO 等待百分比 | 同 top 解读 |

---

## 4. dstat — 综合实时监控（可选）

```bash
dstat -tcmsdnl --top-cpu --top-io 5
```

**参数说明：**
- `-t` 时间戳 | `-c` CPU | `-m` 内存 | `-s` swap | `-d` 磁盘 | `-n` 网络 | `-l` load average
- `--top-cpu`：CPU 占用最高进程
- `--top-io`：IO 最高进程

dstat 每 5 秒一屏，看多屏趋势；若未安装可跳过，uptime + vmstat + top 多次已能完成 60 秒持续概览。

---

## 输出结论模板

**结论需基于 60 秒内的多次/多屏采样，而非单次瞬时值。**

```markdown
## 60 秒概览结论
- **负载趋势**：上升 / 下降 / 平稳（uptime 1/5/15min）
- **疑似瓶颈**：CPU / IO / 内存 / 其他（结合 top 多屏、vmstat 多屏是否**持续**异常）
- **需跟进**：如 zombie、高 wa、高 cs、swap 使用等
```
