# 最佳实践、故障排查与监控

## 4.1 最佳实践

### 4.1.1 内核参数调优

改之前先备份：`sysctl -a > /tmp/sysctl_backup_$(date +%Y%m%d).conf`。以下适用于大部分 Web/数据库场景。

**内存：** vm.swappiness=10（数据库建议 1）、vm.dirty_ratio=10、vm.dirty_background_ratio=5、vm.overcommit_memory=0（Redis 需 1 则单独部署）。  
**网络：** net.core.somaxconn=65535、net.ipv4.tcp_max_syn_backlog=65535、net.core.netdev_max_backlog=50000、net.ipv4.tcp_tw_reuse=1、net.ipv4.tcp_max_tw_buckets=50000、tcp_keepalive_time=600/intvl=30/probes=3、tcp_rmem/wmem、rmem_max/wmem_max=16777216。  
**文件描述符：** fs.file-max=2097152；/etc/security/limits.conf 中 nofile 1048576、nproc 65535。  
持久化：写入 /etc/sysctl.d/99-performance.conf 后 `sysctl -p`。

### 4.1.2 安全加固

- perf：`echo 2 > /proc/sys/kernel/perf_event_paranoid`（非 root 仅用户态）；`kptr_restrict=1`。  
- auditd 监控 perf、tcpdump 执行。  
- tcpdump 抓包文件可能含敏感数据，用后即删。

### 4.1.3 常态化监控

标准栈：node_exporter + Prometheus + Grafana。node_exporter 监听 :9100，启用 systemd、processes、tcpstat 等 collector。详见官方安装与 systemd 配置。

### 4.2 注意事项

- **不要开** net.ipv4.tcp_tw_recycle（NAT 下易导致连接失败，4.12 已移除）。  
- vm.overcommit_memory=1 仅 Redis 必要时使用，同机多服务易 OOM。  
- drop_caches 不要写进 crontab。  
- perf record 不要长时间运行，采样约 30 秒即可。

### 4.2.2 常见错误与解决

| 现象 | 原因 | 解决 |
|------|------|------|
| perf: command not found | 未装对应内核 linux-tools | apt install linux-tools-$(uname -r) |
| perf record Permission denied | perf_event_paranoid | echo 1 > /proc/sys/kernel/perf_event_paranoid 或 sudo |
| iostat 全 0 | sysstat 未启动 | systemctl start sysstat |
| iotop CONFIG_TASK_IO_ACCOUNTING | 内核未开 IO 统计 | 用 pidstat -d 替代 |
| bcc-tools 安装失败 | 内核或 headers | 内核>=4.9，安装 linux-headers-$(uname -r) |
| smem 数据不准 | 无 root | sudo 运行 |

### 4.2.3 工具选择建议

- 快速概览：top / dstat / vmstat。  
- CPU：mpstat → pidstat → perf top。  
- 内存：free → smem → pmap。  
- IO：iostat → iotop → blktrace。  
- 网络：ss → sar → tcpdump。

---

## 5.1 故障排查

### 5.1.1 日志查看

- 系统：`journalctl -xe --since "30 minutes ago" --no-pager`  
- 内核：`dmesg -T | tail -50`  
- syslog：tail -f /var/log/syslog 或 /var/log/messages  
- 认证：tail -f /var/log/auth.log 或 /var/log/secure  

### 5.1.2 常见问题速查

- **load 高、CPU 不高**：多为 D 状态（IO 等待）。`ps aux | awk '$8~/^D/'`、`cat /proc/<PID>/wchan`、iostat 确认；处理：优化 IO、NFS 用 soft、或升级内核。  
- **iowait 高 vs steal 高**：mpstat 区分；iowait=本机磁盘慢，steal=宿主机抢 CPU（找云厂商）。  
- **OOM**：dmesg 看 "out of memory"、Killed process、oom score；处理：查泄漏、调 -Xmx、关键进程 oom_score_adj=-1000、加内存/swap。  
- **网络丢包**：从外到内——ethtool -S（ring/fifo）、softnet_stat（netdev_budget/backlog）、nstat（ListenDrops/BacklogDrop/Prune）、iptables DROP、conntrack table full（调大 nf_conntrack_max）。

### 5.1.3 调试模式

- `strace -p <PID> -f -T -tt -o /tmp/strace.log`：追踪系统调用，-e trace=file 或 network 可过滤。  
- strace 会明显拉低目标进程性能，生产短时使用；高性能场景用 perf trace。

---

## 5.2 性能监控

### 关键指标与告警阈值（摘要）

- CPU：< 70% 正常，> 85% 持续 5 分钟告警。  
- load：< 核数正常，> 核数×2 持续 5 分钟告警。  
- 内存：看 available，< 10% 告警。  
- swap：> 0 且持续增长告警。  
- 磁盘 %util：> 90% 持续 1 分钟告警（SSD 可放宽）。  
- IO await：HDD > 30ms、SSD > 10ms 关注。  
- 网络：带宽 > 85% 标称、TCP 重传率 > 1% 关注。  
- TIME_WAIT > 50000、上下文切换 > 100000/s 关注。

### Prometheus 告警规则

使用 node_exporter 时，可在 Prometheus 中配置告警：HighCpuUsage（idle 反推 > 85% 持续 5m）、HighMemoryUsage（MemAvailable 不足 10%）、HighLoadAverage（load1/核数 > 2）、HighDiskUtilization、DiskSpaceRunningOut、HighNetworkErrors、SwapUsageIncreasing。规则示例见原文 5.2.3，格式为 Prometheus rule groups。

---

## 5.3 备份与恢复

- **sar 历史**：默认 7 天，可改 /etc/sysstat/sysstat 中 HISTORY=30；备份 /var/log/sysstat/ 到远程；查看历史用 `sar -u -f /var/log/sysstat/sa15` 等。  
- **性能基线**：见 [scripts.md](scripts.md) 中的 collect_baseline.sh，建议每周执行，出问题时对比基线。
