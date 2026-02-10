#!/bin/bash
# 文件名：collect_baseline.sh
# 功能：采集性能基线数据
# 建议每周执行一次，保留最近 4 周的基线

set -euo pipefail

BASELINE_DIR="/opt/perf_baseline"
DATE=$(date +%Y%m%d)
OUTPUT="$BASELINE_DIR/baseline_$DATE"
mkdir -p "$OUTPUT"

# 采集 5 分钟的数据
echo "开始采集基线数据（5 分钟）..."

vmstat 1 300 > "$OUTPUT/vmstat.txt" &
iostat -xz 1 300 > "$OUTPUT/iostat.txt" &
mpstat -P ALL 1 300 > "$OUTPUT/mpstat.txt" &
sar -n DEV 1 300 > "$OUTPUT/sar_net.txt" &
pidstat -u -d -r 5 60 > "$OUTPUT/pidstat.txt" &

wait

# 采集快照数据
free -h > "$OUTPUT/free.txt"
df -hT > "$OUTPUT/df.txt"
ss -s > "$OUTPUT/ss.txt"
cat /proc/meminfo > "$OUTPUT/meminfo.txt"
sysctl -a > "$OUTPUT/sysctl.txt" 2>/dev/null

# 清理 30 天前的基线
find "$BASELINE_DIR" -name "baseline_*" -mtime +30 -exec rm -rf {} +

echo "基线数据已保存到 $OUTPUT"
