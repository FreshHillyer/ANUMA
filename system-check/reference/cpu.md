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

```bash
# 每秒采样，显示 CPU 使用率
pidstat -u 1 5

# 只看 CPU 使用率 > 10% 的进程
pidstat -u 1 5 | awk 'NR<=3 || $8>10'

# 查看指定进程的线程级 CPU 使用
pidstat -u -t -p <PID> 1 5
```

## 2.3.3 perf top — 实时查看 CPU 热点函数

```bash
# 实时查看系统级 CPU 热点
perf top

# 只看指定进程
perf top -p <PID>

# 只看用户态函数
perf top -p <PID> --no-children -U
```

**权限**：perf top 默认需要 root。普通用户可调整（生产建议设为 1）：
```bash
echo 1 > /proc/sys/kernel/perf_event_paranoid
echo 'kernel.perf_event_paranoid = 1' >> /etc/sysctl.d/99-perf.conf
sysctl -p /etc/sysctl.d/99-perf.conf
```

## 2.3.4 perf record + perf report — 采样分析

```bash
# 对指定进程采样 30 秒
perf record -p <PID> -g -- sleep 30

# 查看报告
perf report --no-children --sort comm,dso,symbol

# 生成火焰图（需 FlameGraph）
perf script | /opt/FlameGraph/stackcollapse-perf.pl | /opt/FlameGraph/flamegraph.pl > cpu_flame.svg
```

火焰图安装：`git clone https://github.com/brendangregg/FlameGraph.git /opt/FlameGraph`  
解读：横轴为采样比例，纵轴为调用栈；重点看「平顶」函数即 CPU 热点。

## 2.3.5 上下文切换分析

```bash
# 系统级
vmstat 1 | awk '{print $12, $13}'

# 进程级
pidstat -w 1 5
```

- cswch/s：自愿上下文切换（IO 等待等）
- nvcswch/s：非自愿上下文切换（时间片用完被抢占）  
自愿切换高 → 等 IO 或锁；非自愿高 → CPU 竞争激烈。单核超过 1 万/秒需关注。
