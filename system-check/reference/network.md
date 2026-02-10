# 网络排查

当出现连接超时、丢包、带宽打满等问题时，进入网络排查。

## 2.6.1 ss — 连接状态统计

```bash
ss -s
ss -tan state time-wait | wc -l
ss -tn state established | awk '{print $4}' | awk -F: '{print $NF}' | sort | uniq -c | sort -rn | head -10
ss -tlnp
```

经验值：TIME_WAIT 超过 2 万需关注，超过 5 万需优化；ESTABLISHED 要和连接池配置对比。

## 2.6.2 sar — 网络流量统计

```bash
sar -n DEV 1 5
sar -n EDEV 1 5
sar -n TCP,ETCP 1 5
```

关键指标：rxkB/s/txkB/s（带宽）、rxpck/s/txpck/s（包数）、%ifutil（网卡利用率）、retrans/s（> 0 说明有丢包）。

## 2.6.3 nstat — 协议栈计数器

```bash
nstat -az | grep -i tcp
nstat -az | grep -E "TcpRetransSegs|TcpExtTCPLostRetransmit|TcpExtListenOverflows|TcpExtListenDrops|TcpExtTCPAbortOnMemory"
```

重点：TcpRetransSegs（丢包）、TcpExtListenOverflows/Drops（全连接队列溢出）、TcpExtTCPAbortOnMemory（内存不足导致连接中断）。

## 2.6.4 tcpdump — 抓包分析

```bash
tcpdump -i eth0 port 80 -w /tmp/capture.pcap -c 10000
tcpdump -i eth0 host 10.0.0.1 -nn
tcpdump -i eth0 'tcp[tcpflags] & tcp-syn != 0' -nn
tcpdump -i eth0 'tcp[tcpflags] & tcp-rst != 0' -nn
```

生产环境务必加 `-c` 限制包数或 `-G` 限制时间，避免 pcap 撑爆磁盘（建议最多 10 万包或 60 秒）。

## 2.6.5 网卡级排查

```bash
ethtool -S eth0 | grep -i error
ethtool -S eth0 | grep -i drop
ethtool -g eth0
cat /proc/net/softnet_stat
```

/proc/net/softnet_stat 每行对应一个 CPU：第 1 列处理包数，第 2 列 netdev_budget 用完退出次数（> 0 需调大），第 3 列 backlog 满丢弃数（> 0 需调大 netdev_max_backlog）。
