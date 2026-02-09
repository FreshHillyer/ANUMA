# ANUMA

通过大语言模型实现 **A+K 资源亲和隔离优化**：在提供关键 PID/TID 及角色后，完成系统信息采集、瓶颈分析、绑核策略生成与实施，输出优化结果报告。

---

## 功能概览

- **系统信息采集**：调用 `topology-perception` 这个skill来抓取系统拓扑和信息
- **瓶颈分析**：拓扑亲和、Cache 竞争、跨 NUMA 通信、绑核分布、内存压力
- **绑核策略**：生成基于 `taskset` / `numactl` 的可执行脚本（输出至 `tmp/bindcore.sh`）
- **实施与验证**：执行绑核、前后性能对比、校验结果

---

## 项目结构

```
ANUMA/
├── scripts/
│   ├── collect_system_info.py   # 系统信息采集（NPU/CPU 拓扑、亲和、NUMA、LLC、NPU-PID-NUMA 三元组）
│   └── benchmark.sh             # 性能基准脚本（Skill Phase 4 前后对比用）
├── SKILL.md                     # 推理绑核优化 Skill 详细说明
└── README.md
```

Skill 生成的绑核脚本会输出到 Skill 目录下的 `tmp/bindcore.sh`。

---

## Cursor Skill：推理绑核优化

项目内提供 Skill（见 [SKILL.md](SKILL.md)），工作流为：

1. **输入关键 PID/TID 及作用**：整理为关键进程（线程）列表
2. **收集系统信息**：调用 `topology-perception-and-bottleneck-discovery` 
3. **瓶颈分析**：分析拓扑亲和、Cache、通信、绑核分布等问题
4. **生成绑核策略**：输出可执行 `tmp/bindcore.sh` 脚本
5. **实施绑核**：执行 `benchmark.sh` 前后对比 → 执行绑核 → 再次 `benchmark.sh` → 输出优化结果报告

**适用场景**：绑核、推理优化、热点进程（线程）、taskset、numactl、ANUMA 等。

---

## 前置条件

- **环境**：Linux
- **工具**：`taskset`、`numactl`（可选）、`perf`（LLC 采集）、`npu-smi`（NPU 拓扑与进程映射）、`lscpu`、`ps`
- **配置**：按实际环境修改 `scripts/benchmark.sh` 中的基准命令，用于 Skill Phase 4 的前后性能对比

`benchmark.sh` 示例（vLLM 推理压测）：

```bash
docker exec vllm_test-hubin sh -c "cd /workspace/vllm-ascend; bash benchmarks/scripts/run-performance-benchmarks.sh"
```

---

## 使用方式

### 通过 Skill 工作流（推荐）

1. 使用 Cursor 打开项目，确保已启用推理绑核优化 Skill
2. 提供关键 **PID/TID** 及各自**角色**（如主推理进程、Worker、算子下发线程等）
3. 按 Skill 工作流依次完成：采集 → 瓶颈分析 → 生成策略 → 实施绑核 → 验证（含 `benchmark.sh` 前后对比）

详细工作流与模板见 [SKILL.md](SKILL.md)。

### 单独运行采集脚本

采集指定 TID 的系统信息（拓扑、亲和、NUMA、LLC、NPU-PID-NUMA 三元组等），输出 JSON 或 Markdown：

```bash
# 输出 Markdown（含 NPU-PID-NUMA 三元组表格等）
python3 scripts/collect_system_info.py <tid> [tid ...] --md

# 输出 JSON
python3 scripts/collect_system_info.py <tid> [tid ...]
```

TID 可由 `ps -T -p <pid> -o pid,tid,comm` 或 `npu-smi info` 得到；脚本会从 `/proc/<tid>/status` 的 Tgid 解析出 PID。