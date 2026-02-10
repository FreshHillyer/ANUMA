#!/bin/bash
# 文件名：perf_monitor.sh
# 功能：持续采集性能数据，适合等待问题复现时使用
# 用法：sudo bash perf_monitor.sh [采样间隔秒数] [持续时间秒数]

set -euo pipefail

INTERVAL="${1:-5}"
DURATION="${2:-3600}"
OUTPUT="/tmp/perf_monitor_$(date +%Y%m%d_%H%M%S).csv"

echo "timestamp,load1,load5,load15,cpu_us,cpu_sy,cpu_wa,cpu_st,mem_used_pct,swap_used_mb,disk_util,net_rx_kb,net_tx_kb,tcp_estab,tcp_tw,context_switch,interrupts" > "$OUTPUT"

END_TIME=$((SECONDS + DURATION))

echo "开始监控，间隔 ${INTERVAL}s，持续 ${DURATION}s，输出: $OUTPUT"

while [ $SECONDS -lt $END_TIME ]; do
    TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')

    # load average
    read LOAD1 LOAD5 LOAD15 <<< $(awk '{print $1, $2, $3}' /proc/loadavg)

    # CPU（取 vmstat 第二行数据）
    read CPU_US CPU_SY CPU_WA CPU_ST <<< $(vmstat 1 2 | tail -1 | awk '{print $13, $14, $16, $17}')

    # 内存使用率
    MEM_USED_PCT=$(free | awk '/Mem:/{printf "%.1f", ($3/$2)*100}')

    # swap 使用量（MB）
    SWAP_USED=$(free -m | awk '/Swap:/{print $3}')

    # 磁盘最大 %util
    DISK_UTIL=$(iostat -xz 1 2 | awk '/^[a-z]/{if($NF+0 > max) max=$NF+0} END{print max+0}')

    # 网络流量（取第一个非 lo 网卡）
    read NET_RX NET_TX <<< $(sar -n DEV 1 1 2>/dev/null | awk '/Average:/ && !/lo/ && !/IFACE/{print $5, $6; exit}' || echo "0 0")

    # TCP 连接数
    TCP_ESTAB=$(ss -tn state established 2>/dev/null | wc -l)
    TCP_TW=$(ss -tan state time-wait 2>/dev/null | wc -l)

    # 上下文切换和中断
    read CS INTR <<< $(vmstat 1 2 | tail -1 | awk '{print $12, $11}')

    echo "$TIMESTAMP,$LOAD1,$LOAD5,$LOAD15,$CPU_US,$CPU_SY,$CPU_WA,$CPU_ST,$MEM_USED_PCT,$SWAP_USED,$DISK_UTIL,$NET_RX,$NET_TX,$TCP_ESTAB,$TCP_TW,$CS,$INTR" >> "$OUTPUT"

    sleep "$INTERVAL"
done

echo "监控结束，数据文件: $OUTPUT"
echo "共 $(wc -l < "$OUTPUT") 条记录"
