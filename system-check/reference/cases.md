# 实际应用案例

以下四个案例对应常见生产场景：Java CPU 100%、MySQL iowait 高、load 高但 CPU 不高、网络丢包。每案给出场景、排查步骤、根因与解决方案。

---

## 案例一：Java 应用 CPU 100%

**场景：** 线上 Java 服务突然 CPU 飙到 100%，接口响应超时。

**排查步骤：**
1. `top -bn1 | grep java` → 确认 PID（如 12345）
2. `top -Hp 12345 -bn1 | head -20` → 找 CPU 最高的线程（如 12378）
3. `printf "%x\n" 12378` → 转 16 进制（jstack 用，如 305a）
4. `jstack 12345 > /tmp/jstack_12345.txt`
5. `grep -A 30 "nid=0x305a" /tmp/jstack_12345.txt` → 看该线程栈

**典型根因：** 正则表达式回溯导致 CPU 死循环（ReDoS）。栈里常见 `Pattern$GroupHead.match`、`Pattern$Loop.match` 等，对应有缺陷的正则（如邮箱校验）在特定输入下指数级回溯。

**解决：** 临时重启；根治：替换正则或加超时；预防：对正则做 ReDoS 检测。进阶可用 perf + perf-map-agent 生成 Java 火焰图定位到方法级。

---

## 案例二：MySQL iowait 高

**场景：** 数据库服务器 iowait 持续 30%+，MySQL 慢查询增多，业务超时。

**排查步骤：**
1. `iostat -xz 1 3` → 确认 %util、w_await 高
2. `iotop -oP -b -n 3 -d 1` → 确认是 mysqld 在打 IO
3. `mysql -e "SHOW PROCESSLIST\G"`、慢查询日志、`pt-query-digest` 分析

**典型根因：** 全表扫描（缺索引）、Buffer Pool 过小、脏页刷新参数不适配 SSD。

**解决：** 加复合索引；调大 `innodb_buffer_pool_size`（如物理内存 60–70%）；SSD 上设置 `innodb_io_capacity`/`innodb_io_capacity_max`、`innodb_flush_neighbors=0`；重启 MySQL 后用 iostat 验证 %util、await 下降。

---

## 案例三：load average 高但 CPU 使用率不高

**场景：** 8 核机器 load 飙到 50+，top 显示 CPU 仅 30%。

**排查步骤：**
1. `vmstat 1 5` → 看 b 列持续很大（如 40+），说明大量进程处于 D 状态
2. `ps aux | awk '$8~/^D/{print $0}'` → 找出 D 状态进程（如大量 rsync）
3. `iostat -xz 1 3`、`iotop -oP -b -n 3` → 确认磁盘 IO 打满
4. `crontab -l` → 看是否多台机器同时备份到本机

**典型根因：** 备份未错峰，多台同时 rsync 到同一台，磁盘 IO 饱和，进程在等 IO（D 状态），load 飙高。

**解决：** 临时 kill 部分 rsync；根治：备份错峰（每台间隔数分钟）；优化：rsync 加 `--bwlimit` 限速。

---

## 案例四：网络丢包

**场景：** 应用连接超时，ping 目标机偶现丢包。

**排查步骤：**
1. `ping -c 100 10.0.0.2` 确认丢包率
2. `ethtool -S eth0 | grep -E "drop|error|fifo"` → 网卡 rx_dropped 等
3. `ethtool -g eth0` → ring buffer 是否过小，必要时 `ethtool -G eth0 rx 4096`
4. `cat /proc/net/softnet_stat` → 第 2 列（netdev_budget）、第 3 列（backlog）是否增长
5. 若软中断集中单核，可启用 RPS 分散：`echo "ff" > /sys/class/net/eth0/queues/rx-0/rps_cpus`
6. 再次 ping 验证丢包是否消失

**典型根因：** 网卡 ring buffer 太小、或单核处理不过来导致 backlog/netdev_budget 丢包。

**解决：** 调大 ring buffer、netdev_max_backlog；用 RPS/RFS 或 irqbalance 分散软中断。
