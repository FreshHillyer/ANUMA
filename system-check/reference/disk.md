# 磁盘 IO 排查

当 %wa 偏高、vmstat 的 b 列持续 > 0、或应用日志出现 IO 超时时，进入磁盘 IO 排查。

## 2.5.1 iostat — 磁盘 IO 统计

```bash
iostat -xz 1 5
```

**关键指标：**

| 指标 | 含义 | 告警阈值 |
|------|------|----------|
| %util | 设备繁忙百分比 | > 80% 说明 IO 接近饱和（SSD 可更高） |
| r_await / w_await | 读/写平均耗时（ms） | HDD > 20ms、SSD > 5ms 需关注 |
| aqu-sz | 平均队列长度 | > 4 说明 IO 排队严重 |
| r/s + w/s | IOPS | 对比磁盘标称 IOPS |
| rkB/s + wkB/s | 吞吐量 | 对比磁盘标称带宽 |

注意：%util 对 SSD/RAID 可能不准确，要结合 await 判断。svctm 已废弃，不要参考。

## 2.5.2 iotop — 定位 IO 进程

```bash
iotop -oP
iotop -oP -b -n 5 -d 1   # 批量模式，适合脚本
```

## 2.5.3 pidstat — 进程级 IO 统计

```bash
pidstat -d 1 5
pidstat -d -p <PID> 1 5
```

## 2.5.4 blktrace — 块设备级追踪

```bash
blktrace -d /dev/sda -o trace -w 10
blkparse -i trace.blktrace.0 -o trace.txt
btt -i trace.blktrace.0 -o btt_output
```

生产环境短时间采样即可，不要长时间运行。

## 2.5.5 文件系统级排查

```bash
df -hT
df -i                                    # inode 耗尽也会导致无法写入
du -sh /* 2>/dev/null | sort -rh | head -10
lsof +L1                                 # 已删除但未释放的文件（进程仍占用）
```
