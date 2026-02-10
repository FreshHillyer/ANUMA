# CPU 深入排查

当全局概览发现 CPU 是瓶颈时（us+sy 高、wa 低、r 值大），进入 CPU 深入排查。

## 2.3.1 mpstat — 查看每个 CPU 核心的使用情况

```bash
mpstat -P ALL 1 5
```

**排查要点：**
- 如果某个核 100% 而其他核空闲 → 单线程应用瓶颈，或中断未分散（检查 `/proc/interrupts`）
- %sys 某个核特别高 → 可能是锁竞争或系统调用密集
- %soft 某个核特别高 → 网络软中断集中在一个核上，需要配置 RPS/RFS 或 irqbalance

## 2.3.2 pidstat — 定位 CPU 占用进程

先根据pidstat 筛选高CPU应用，记录PID。然后查看**指定PID**的CPU使用。
```bash
# 只看 CPU 使用率 > 50% 的进程
pidstat -u 1 5 | awk 'NR<=3 || $8>50'

# 查看指定进程的线程级 CPU 使用
pidstat -u -t -p <PID> 1 5
```

## 2.3.3 perf top — 实时查看 CPU 热点函数

```bash
# 只看指定进程
perf top -p <PID>

# 只看用户态函数
perf top -p <PID> --no-children -U
```

## 2.3.4 perf record + perf report — 采样分析

```bash
# 对指定进程采样 30 秒
perf record -p <PID> -g -- sleep 30

# 查看报告
perf report --no-children --sort comm,dso,symbol ｜ head 50
```

## 2.3.5 上下文切换分析

先筛选上下文切换高的进程（如cswch/s > 1000），再针对**指定PID**持续追踪
```bash
# 针对指定进程PID
pidstat -w -p <PID> 1 5
```


- cswch/s：自愿上下文切换（IO 等待等）
- nvcswch/s：非自愿上下文切换（时间片用完被抢占）  
自愿切换高 → 等 IO 或锁；非自愿高 → CPU 竞争激烈。单核超过 1 万/秒需关注。
