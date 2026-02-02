### 系统瓶颈分析的详细分析

**输入**：推理业务相关的关键拓扑，包含关键进程（线程）。

**动作**：
1. 使用系统只读命令做**系统状态验证与摘要**：
   - `mpstat -p <pids> 1`查看各CPU使用率
   - `cat /sys/devices/virtual/workqueue/dev<id>_sq_send_wq/cpumask`查看NPU的CANN驱动CPU分布
   - `perf stat -e LLC-load,LLC-load-misses -p <pids>` 采集LLC-load/LLC-load-misses 的数目
   - `numastat -p <pids>` 采集进程的内存申请分布
   - `cat /proc/<pids>/task/<tids>/stat | awk '{print $39}'`查看进程/线程当前运行在的cpu位置
   - `taskset -p` 采集指定进程（线程）的CPU亲和信息
   - `npu-smi info -t topo` 查看NPU的卡和NUMA的拓扑亲和
   - `lscpu`（CPU/NUMA 拓扑）查看系统资源拓扑
   - `top -bn1` 或 `ps`（进程（线程） CPU 占用）、`cat /proc/loadavg`（负载）

   - 其他你认为可能影响性能表现的信息
   
2. 分析当前的 **业务热点进程（线程）信息**，着重分析其中的潜在瓶颈，包括但不限于
   - 拓扑亲和分配错误导致算子下发速度降低
   - L3cache竞争过大导致访存速度降低，进程（线程）间通信数目过大
   - 存在较大进程（线程）间通信的进程（线程），物理部署遥远（跨P）导致通信速度降低
   - 绑核过于集中在部分CPU，导致CPU资源占有率过高，调度竞争导致速度降低
   - 单NUMA内的内存使用率过高，导致内存频繁刷入刷出，访存速度降低

**输出**：热点进程（线程）列表 + 潜在瓶颈分析报告（markdown）。

**重要补充**：
1. 已知在 多Worker的并行计算中，时延取决于最慢的Worker效率。
2. 已知LLC cache miss造成的访存时延影响极大，且算子下发对应线程延迟极度敏感。
3. 算子下发线程对NPU亲和关系极度敏感，亲和部署会提升下发速度。
3. 已知线程粒度的绑核能够更好的使用L1L2 cache

**状态分析报告模板**：

```markdown
# 系统状态分析报告

## 业务热点进程（线程）列表
| PID | 进程（线程）名 | 角色/依据 |  具体信息  |
|-----|--------|-----------|-----｜
| ... | ...    | ...       |     ｜

## 潜在瓶颈分析报告
```
