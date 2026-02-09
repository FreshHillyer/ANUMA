# ANUMA

**推理侧主机资源优化仓库**：基于大语言模型，对关键推理进程/线程做 **绑核与 NUMA 亲和优化**，并对 **干扰源** 做识别与迁移/限制，从而降低延迟与抖动、提升吞吐。

两大优化方向互补：先做 **绑核优化**（关键进程亲和与拓扑对齐），再做 **干扰缓解**（迁移或限制与关键进程争抢资源的干扰进程）。

---

## 功能概览

| 方向 | 目标 | 主要动作 |
|------|------|----------|
| **绑核优化** | 关键进程/线程的 CPU 亲和与 NUMA 放置 | 系统信息采集 → 瓶颈分析 → 生成 `taskset`/`migratepages` 策略 → 实施绑核 → 前后性能对比 |
| **干扰缓解** | 识别并弱化与关键进程争抢资源的进程 | 采集关键进程 + 干扰候选与资源压力 → 按压力判定干扰源 → 生成迁移/限制脚本 → 实施并验证 |

- **绑核优化**：消除因拓扑分布不当导致的长尾延迟与抖动（NPU 亲和、NUMA、Cache、对称部署等）。
- **干扰缓解**：识别在 CPU、Cache、内存带宽、网络、HCCS、磁盘 I/O 上与关键进程竞争的进程，通过迁移或限制减轻干扰。

**适用场景**：NPU/GPU 推理（如 vLLM-ascend）、Linux 主机侧部署、绑核、taskset、numactl、干扰优化、ANUMA。

---

## 项目结构

```
ANUMA/
├── inference-core-binding-optimization/   # 绑核优化
│   ├── scripts/
│   │   ├── collect_system_info.py        # 系统信息采集（拓扑、亲和、NUMA、LLC、NPU-PID-NUMA 等）
│   │   └── benchmark.sh                  # 性能基准（实施前后对比）
│   └── SKILL.md                          # 绑核优化 Skill 详细说明
├── interference-mitigation/              # 干扰缓解
│   ├── scripts/
│   │   ├── collect_system_info.py        # 关键进程系统信息
│   │   ├── collect_interference.py       # 干扰候选与资源压力采集
│   │   └── benchmark.sh                  # 性能基准（实施前后对比）
│   ├── reference/
│   │   └── interference_types.md         # 干扰类型与缓解策略参考
│   ├── test/
│   │   └── busycpu.py                    # 测试用
│   └── SKILL.md                          # 干扰缓解 Skill 详细说明
└── README.md
```

各 Skill 生成的执行脚本（如 `bindcore.sh`、`mitigate_interference.sh`）输出到对应 Skill 目录下的 `tmp/`。

---

## 两大优化方向

### 1. 绑核优化（inference-core-binding-optimization）

**目的**：让关键推理进程/线程获得合适的 CPU 与 NUMA 亲和，减少 Cache 竞争与跨 NUMA 通信，实现拓扑对称部署。

**工作流**：关键进程发现 → 系统信息采集 → 瓶颈分析 → 绑核策略生成 → 实施与验证（含 `benchmark.sh` 前后对比）。

**输出**：可执行的 `tmp/bindcore.sh`（`taskset`、`migratepages` 等）。

详见 [inference-core-binding-optimization/SKILL.md](inference-core-binding-optimization/SKILL.md)。

### 2. 干扰缓解（interference-mitigation）

**目的**：找出在 CPU、Cache、内存带宽、网络、HCCS、磁盘 I/O 上与关键进程竞争的进程，通过迁移或限制降低干扰。

**工作流**：关键进程发现 → 系统信息与干扰候选采集 → 按资源压力识别干扰源并分类 → 生成缓解策略 → 实施与验证（含 `benchmark.sh` 前后对比）。

**输出**：可执行的 `tmp/mitigate_interference.sh`（迁移：`taskset`、`migratepages`；限制：`renice`、`ionice`、cgroups 等）。

**推荐顺序**：先完成绑核优化，再运行干扰缓解，对干扰源做迁移/限制。

详见 [interference-mitigation/SKILL.md](interference-mitigation/SKILL.md)，干扰类型与策略见 [interference-mitigation/reference/interference_types.md](interference-mitigation/reference/interference_types.md)。

---

## 前置条件

- **环境**：Linux
- **权限**：root 或具备 `CAP_SYS_NICE` 等能力（taskset、migratepages、cgroups 等）；干扰缓解执行前需用户确认
- **工具**：`taskset`、`numactl`（可选）、`perf`（LLC 等）、`npu-smi`（NPU 拓扑与进程映射）、`lscpu`、`ps`
- **配置**：按实际环境修改各子项目下 `scripts/benchmark.sh`，用于优化前后的性能对比

---

## 使用方式

### 推荐：按 Skill 工作流（Cursor）

1. 用 Cursor 打开本仓库，启用 **inference-core-binding-optimization** 与 **interference-mitigation** 两个 Skill。
2. 提供关键 **PID/TID** 及**角色**（如主进程、Worker、算子下发线程等）。
3. **先做绑核优化**：按 [inference-core-binding-optimization/SKILL.md](inference-core-binding-optimization/SKILL.md) 完成采集 → 瓶颈分析 → 生成并执行 `tmp/bindcore.sh` → 跑 `benchmark.sh` 对比。
4. **再做干扰缓解**（可选）：按 [interference-mitigation/SKILL.md](interference-mitigation/SKILL.md) 完成干扰采集 → 识别干扰源 → 生成并执行 `tmp/mitigate_interference.sh` → 跑 `benchmark.sh` 对比。

### 单独跑采集脚本

**绑核优化**：采集指定 TID 的系统信息（拓扑、亲和、NUMA、LLC、NPU-PID-NUMA 等）：

```bash
cd inference-core-binding-optimization/scripts
python3 collect_system_info.py <tid> [tid ...] --md   # 或去掉 --md 输出 JSON
```

**干扰缓解**：采集关键进程信息 + 干扰候选与资源压力（`--exclude-pid` 排除关键 PID，`--top N` 限制候选数量）：

```bash
cd interference-mitigation/scripts
python3 collect_system_info.py <tid> [tid ...] --md
python3 collect_interference.py --exclude-pid <pid1>,<pid2>,... --top 30 --md
```

TID 可通过 `ps -T -p <pid> -o pid,tid,comm` 或 `npu-smi info` 获取。
