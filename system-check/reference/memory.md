# 内存排查

当发现 swap 使用量增长、available 内存持续下降、或进程被 OOM Killer 杀掉时，进入内存排查。

## 2.4.1 free — 内存概览

```bash
free -h
```

**关键点：**
- 看 **available**，不要看 free。available 包含可回收的 buff/cache
- available < 总内存的 10% 时需要警惕
- swap used > 0 且持续增长，说明物理内存不够用
- shared 列是 tmpfs 使用量，部分应用（如 PostgreSQL）会用大量 shared memory

## 2.4.2 /proc/meminfo — 详细内存分布

```bash
cat /proc/meminfo | grep -E "MemTotal|MemFree|MemAvailable|Buffers|Cached|SwapTotal|SwapFree|Slab|SReclaimable|SUnreclaim|Dirty|Writeback|AnonPages|Mapped|Shmem|HugePages"
```

**重点关注：** Slab/SUnreclaim（内核 slab，持续增长可能内核泄漏）、Dirty/Writeback（过高说明 IO 跟不上）、AnonPages（应用实际使用）、HugePages_Total（大页配置）。

## 2.4.3 slabtop — 内核 slab 内存分析

```bash
slabtop -o | head -20
slabtop -d 2   # 持续监控
```

若 dentry 或 inode_cache 异常大，可手动释放（业务高峰期慎用）：
```bash
echo 2 > /proc/sys/vm/drop_caches   # 只释放 dentries 和 inodes
```

## 2.4.4 smem — 查看进程真实内存占用

```bash
# 安装：yum install -y smem / apt install -y smem
smem -rkt -s pss | head -20
```

用 **PSS** 而非 RSS：PSS 按比例分摊共享内存，更准确；RSS 会重复计算共享库。

## 2.4.5 进程级内存分析

```bash
pmap -x <PID> | tail -1
cat /proc/<PID>/status | grep -E "VmSize|VmRSS|VmSwap|Threads"
cat /proc/<PID>/smaps_rollup
```

## 2.4.6 OOM Killer 分析

```bash
dmesg | grep -i "oom\|out of memory" | tail -20
dmesg | grep "Killed process"
cat /proc/<PID>/oom_score
echo -1000 > /proc/<PID>/oom_score_adj   # 永不 OOM（-1000～1000）
```
