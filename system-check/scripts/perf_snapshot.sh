#!/bin/bash
# 文件名：perf_snapshot.sh
# 功能：一键收集系统性能快照，输出到指定目录
# 用法：sudo bash perf_snapshot.sh [输出目录]

set -euo pipefail

OUTPUT_DIR="${1:-/tmp/perf_snapshot_$(date +%Y%m%d_%H%M%S)}"
mkdir -p "$OUTPUT_DIR"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

collect() {
    local name="$1"
    shift
    log "采集 $name ..."
    "$@" > "$OUTPUT_DIR/$name.txt" 2>&1 || echo "采集 $name 失败: $?" >> "$OUTPUT_DIR/errors.log"
}

log "开始采集，输出目录: $OUTPUT_DIR"

# 基础信息
collect "uname" uname -a
collect "uptime" uptime
collect "date" date '+%Y-%m-%d %H:%M:%S %Z'
collect "hostname" hostname -f

# CPU 相关
collect "top_snapshot" bash -c "top -bn1 | head -50"
collect "mpstat" mpstat -P ALL 1 5
collect "pidstat_cpu" pidstat -u 1 5
collect "pidstat_context_switch" pidstat -w 1 5

# 内存相关
collect "free" free -h
collect "meminfo" cat /proc/meminfo
collect "slabtop" slabtop -o
collect "smem" bash -c "smem -rkt -s pss 2>/dev/null || echo 'smem not installed'"

# 磁盘 IO 相关
collect "iostat" iostat -xz 1 5
collect "pidstat_io" pidstat -d 1 5
collect "df" df -hT
collect "df_inode" df -i

# 网络相关
collect "ss_summary" ss -s
collect "ss_established" bash -c "ss -tn state established | head -100"
collect "ss_time_wait_count" bash -c "ss -tan state time-wait | wc -l"
collect "ss_listen" ss -tlnp
collect "netstat_stats" bash -c "nstat -az 2>/dev/null || netstat -s"

# vmstat 采样
collect "vmstat" vmstat 1 10

# dmesg 最近的错误
collect "dmesg_errors" bash -c "dmesg -T 2>/dev/null | tail -100"
collect "dmesg_oom" bash -c "dmesg | grep -i 'oom\|out of memory\|killed process' || echo 'No OOM events'"

# 进程列表
collect "ps_aux" bash -c "ps aux --sort=-%mem | head -30"
collect "ps_d_state" bash -c "ps aux | awk '\$8~/D/' || echo 'No D state processes'"

# 系统日志
collect "journal_recent" bash -c "journalctl --since '10 minutes ago' --no-pager 2>/dev/null | tail -200 || tail -200 /var/log/syslog 2>/dev/null || echo 'No syslog access'"

log "采集完成，文件列表："
ls -la "$OUTPUT_DIR/"

# 打包
tar czf "${OUTPUT_DIR}.tar.gz" -C "$(dirname "$OUTPUT_DIR")" "$(basename "$OUTPUT_DIR")"
log "已打包: ${OUTPUT_DIR}.tar.gz"
log "大小: $(du -sh "${OUTPUT_DIR}.tar.gz" | awk '{print $1}')"
