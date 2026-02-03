### 潜在瓶颈分析（详细）

对应 SKILL 七步：**Step 3 细粒度信息采集**的输出 → **Step 4 潜在瓶颈分析**的输入与动作。

**输入**：Step 3 的热点进程（线程）及其关键信息（推理业务相关的关键拓扑、关键进程（线程））。

**采集方式（降低 LLM 并发/解析/token 消耗）**：

- 由 Agent **一次调用** `scripts/collect_bottleneck_info.py <pid1> [pid2 ...]`，脚本在本地**并行执行**各项只读命令，在脚本内对输出做 **parse**，只保留有效结构化信息，输出**单一摘要**（JSON 或 `--md` 紧凑 Markdown）。Agent 仅根据该摘要做瓶颈分析，无需多次调工具、不解析冗长原始输出，省 token。
- **原始命令列表**：以下命令供脚本实现或人工排查使用；若由 LLM 直接逐条执行，存在无法并发、解析冗长、消耗 token 的问题，故不推荐。

**动作**：
1. **系统状态验证与摘要**（建议通过脚本并行采集，数据源对应关系）：
   - `mpstat -p <pids> 1` → 各 CPU 使用率
   - `cat /sys/devices/virtual/workqueue/dev<id>_sq_send_wq/cpumask` → NPU CANN 驱动 CPU 分布
   - `perf stat -e LLC-load,LLC-load-misses -p <pids>` → LLC-load / LLC-load-misses 数目
   - `numastat -p <pids>` → 进程内存申请分布
   - `cat /proc/<pids>/task/<tids>/stat | awk '{print $39}'` → 进程/线程当前运行 CPU
   - `taskset -p <pid>` → 进程 CPU 亲和
   - `npu-smi info -t topo` → NPU 与 NUMA 拓扑亲和
   - `lscpu` → CPU/NUMA 拓扑
   - `top -bn1` / `ps`、`cat /proc/loadavg` → 进程占用与负载
   
2. 分析当前的 **业务热点进程（线程）信息**，着重分析其中的潜在瓶颈，包括但不限于
   - 拓扑亲和分配错误导致算子下发速度降低
   - L3cache竞争过大导致访存速度降低，进程（线程）间通信数目过大
   - 存在较大进程（线程）间通信的进程（线程），物理部署遥远（跨P）导致通信速度降低
   - 绑核过于集中在部分CPU，导致CPU资源占有率过高，调度竞争导致速度降低
   - 单NUMA内的内存使用率过高，导致内存频繁刷入刷出，访存速度降低

**输出**：热点进程（线程）列表 + 潜在瓶颈分析报告（markdown）。

**重要补充**：
1. 已知在多 Worker 的并行计算中，时延取决于最慢的 Worker 效率。
2. 已知 LLC cache miss 造成的访存时延影响极大，且算子下发对应线程延迟极度敏感。
3. 算子下发线程对 NPU 亲和关系极度敏感，亲和部署会提升下发速度。
4. 已知线程粒度的绑核能够更好地使用 L1/L2 cache。

**潜在瓶颈分析报告模板**：

```markdown
# 潜在瓶颈分析报告

## 瓶颈摘要
（拓扑亲和、Cache、通信、绑核分布、内存等）

## 热点进程（线程）与瓶颈对应
| 瓶颈问题 | PID | 进程（线程）名 | 具体信息 |
|----------|-----|----------------|----------|
| ...      | ... | ...            | ...      |
```
