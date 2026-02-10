# 附录：命令速查与术语表

## A. 命令速查表

```bash
# === 全局概览 ===
uptime                          # 查看 load average
top -bn1 | head -20             # CPU/内存概览
vmstat 1 10                     # 系统级快照（CPU/内存/IO/上下文切换）
dstat -tcmsdnl 5                # 综合实时监控

# === CPU ===
mpstat -P ALL 1 5               # 每个 CPU 核心使用率
pidstat -u 1 5                  # 进程级 CPU 使用率
pidstat -w 1 5                  # 进程级上下文切换
perf top -p <PID>               # 实时 CPU 热点函数
perf record -p <PID> -g -- sleep 30  # CPU 采样

# === 内存 ===
free -h                         # 内存概览（看 available）
smem -rkt -s pss                # 进程真实内存（PSS）
slabtop -o                      # 内核 slab 内存
cat /proc/<PID>/status          # 进程内存详情
dmesg | grep -i oom             # OOM 事件

# === 磁盘 IO ===
iostat -xz 1 5                  # 磁盘 IO 统计
iotop -oP                       # IO 进程排名
pidstat -d 1 5                  # 进程级 IO
df -hT                          # 文件系统使用率
df -i                           # inode 使用率
lsof +L1                        # 已删除未释放的文件

# === 网络 ===
ss -s                           # 连接状态汇总
ss -tn state established        # ESTABLISHED 连接
ss -tan state time-wait | wc -l # TIME_WAIT 数量
sar -n DEV 1 5                  # 网卡流量
nstat -az | grep -i tcp         # TCP 协议栈计数器
tcpdump -i eth0 port 80 -c 1000 -w /tmp/cap.pcap  # 抓包
ethtool -S eth0                 # 网卡统计
```

## B. CPU 状态术语表

| 术语 | 英文 | 解释 |
|------|------|------|
| us | user | 用户态 CPU 时间，运行应用代码 |
| sy | system | 内核态 CPU 时间，系统调用、内核线程 |
| ni | nice | 低优先级用户态 CPU 时间（nice > 0 的进程） |
| id | idle | 空闲 CPU 时间 |
| wa | iowait | 等待 IO 完成的 CPU 时间（CPU 空闲但有进程在等 IO） |
| hi | hardware interrupt | 硬中断处理时间 |
| si | software interrupt | 软中断处理时间（网络包处理、定时器等） |
| st | steal | 虚拟机被宿主机偷走的 CPU 时间 |

## C. 进程状态术语表

| 状态 | 含义 | 说明 |
|------|------|------|
| R | Running | 正在运行或在运行队列中等待 |
| S | Sleeping | 可中断睡眠，等待事件完成 |
| D | Disk Sleep | 不可中断睡眠，通常在等待 IO，不能被 kill -9 杀掉 |
| Z | Zombie | 僵尸进程，已退出但父进程没有 wait() 回收 |
| T | Stopped | 被信号停止（SIGSTOP/SIGTSTP） |
| t | Tracing stop | 被调试器（ptrace）停止 |
| X | Dead | 已退出，正常情况下看不到 |

## D. 常用内核参数参考值

| 参数 | 默认值 | 建议值 | 适用场景 |
|------|--------|--------|----------|
| vm.swappiness | 60 | 10（通用）/ 1（数据库） | 所有服务器 |
| vm.dirty_ratio | 20 | 10 | IO 密集型 |
| vm.dirty_background_ratio | 10 | 5 | IO 密集型 |
| net.core.somaxconn | 128 | 65535 | Web 服务器 |
| net.ipv4.tcp_max_syn_backlog | 128 | 65535 | 高并发服务 |
| net.core.netdev_max_backlog | 1000 | 50000 | 高流量网卡 |
| net.ipv4.tcp_tw_reuse | 0 | 1 | 短连接场景（非 NAT） |
| net.ipv4.tcp_keepalive_time | 7200 | 600 | 长连接服务 |
| fs.file-max | 系统默认 | 2097152 | 高并发服务 |
| kernel.perf_event_paranoid | 2 | 1 | 需要 perf 排查的环境 |
