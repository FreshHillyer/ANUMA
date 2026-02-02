---
name: inference-core-binding-optimization
description: Collects business topology via external API, combines AI inference framework info for hotspot process identification and system state analysis, generates and applies CPU/NUMA core-binding strategy with verification. Use when the user mentions business topology, core binding, inference optimization, hotspot processes, taskset, numactl, or ANUMA inference optimization.
---

# 推理绑核优化

实现「采集业务拓扑 → 热点与状态分析 → 生成绑核策略 → 实施绑核 → 输出优化结果」的完整工作流。拓扑来自外部 API（点、边、属性），框架信息来自对话或网页，绑核由 agent 执行并验证。

详细 API 约定、绑核命令与报告结构见 [reference.md](reference.md)。

---

## 何时使用

- 用户提及业务拓扑、绑核、推理优化、热点进程、taskset、numactl 或 ANUMA 推理优化。
- 需要根据进程树与关系图做热点识别并生成/实施 CPU/NUMA 绑核策略时。

---

## 前置与配置

- **拓扑 API**：base URL 与认证（如 Bearer token、API Key）由用户在对话中提供，或从环境变量读取（如 `ANUMA_TOPOLOGY_API_URL`、`ANUMA_TOPOLOGY_API_KEY`）。若 API 返回格式与 reference 中的点/边/属性模板不一致，由用户补充说明。
- **环境**：目标为 Linux；需具备 `taskset`、`numactl`（可选）、`curl`、`jq`（用于解析 API 响应）。绑核与验证在目标机器上执行。

---

## 五步工作流

### Step 1：采集系统业务拓扑

<!-- **输入**：拓扑 API 的 base URL、认证方式（对话或环境变量/配置）。

**动作**：
1. 调用外部 API 获取进程树与关系图（GET 或 POST 按实际 API 约定）。
2. 解析响应为**点（nodes）、边（edges）、属性（attributes）**三部分：点即进程/实体（至少含 id，可选 pid、name、type）；边即关系（source、target，可选 type）；属性为图级或节点级附加信息。
3. 将结构化拓扑保存为本地 JSON 或保留在上下文中，供 Step 2 使用。

**输出**：结构化拓扑数据（点、边、属性）。若 API 字段名与 reference 示例不同，做字段映射并注明。 -->

**动作** 使用`scripts/get_topology.py` 读取压缩后的拓扑信息

**输出**：压缩后的拓扑信息

---

### Step 2：热点识别与系统状态分析报告

**输入**：Step 1 的拓扑数据 + 「AI 推理框架额外信息」。

**框架信息获取方式（二选一或组合）**：
- **普通文本输入**：从用户对话中抽取框架名、模型名、QPS、已知热点进程名、角色（推理主进程/预处理/辅助）等。
- **网页信息抓取**：用户提供 URL 时，使用 MCP 或可用工具抓取该 URL 内容，提炼与推理部署、绑核建议、推荐 CPU/NUMA 相关的关键信息，整理为结构化摘要。

**补充信息**：vLLM官方文档分析，vLLM的LLM Engine在系统层的进程架构设计如下：
关键组件进程架构
1. LLMEngine与AsyncLLMEngine：
   - LLMEngine是同步接口，通过EngineCoreClient与后端通信
   - AsyncLLMEngine是异步接口，专为在线服务设计，使用AsyncMPClient
2. Worker进程模型：
   - 采用"一个进程控制一个加速器设备"的模型
   - Worker进程数量 = tensor_parallel_size × pipeline_parallel_size
   - 每个Worker负责一个GPU或其他加速器设备
3. 进程间通信机制：
   - 基于ZMQ(ZeroMQ)实现消息传递，使用ROUTE

**动作**：
1. 结合拓扑中的点、边与属性，识别与推理相关的**业务热点进程**（如框架主进程、高 CPU 进程、关键服务进程、 高通信进程、高L3cache使用进程）。
2. 使用系统只读命令做**系统状态验证与摘要**：如 `lscpu`（CPU/NUMA 拓扑）、`top -bn1` 或 `ps`（进程 CPU 占用）、`cat /proc/loadavg`（负载）、必要时 `numactl -H`。将结果与拓扑、框架信息结合。
3. 按下方「状态分析报告模板」输出**业务热点进程列表**与**系统状态分析报告**。

**输出**：热点进程列表 + 系统状态分析报告（markdown）。

**状态分析报告模板**：

```markdown
# 系统状态分析报告

## 业务热点进程列表
| PID | 进程名 | 角色/依据 |
|-----|--------|-----------|
| ... | ...    | ...       |

## 系统状态摘要
- CPU 核数 / NUMA 节点：（来自 lscpu）
- 当前负载/关键进程占用：（来自 top/loadavg）
- 与拓扑、框架信息的简要结论
```

---

### Step 3：生成绑核策略

**输入**：Step 2 的热点进程列表与系统状态分析报告。

**动作**：根据热点进程、CPU/NUMA 拓扑与推理负载特点，为每个关键进程给出 CPU 亲和性（taskset）或 NUMA 绑定（numactl）建议；区分推理主进程、数据/预处理进程、辅助进程，给出隔离与亲和建议。输出可执行命令列表及执行顺序；对未启动进程给出带 taskset/numactl 的启动命令模板。

**输出**：可执行的绑核命令列表 + 适用 PID/进程名 + 执行顺序与注意事项。

**绑核策略输出模板**：

```markdown
# 绑核策略

## 已运行进程
| 进程/PID | 建议命令 |
|----------|----------|
| ...      | taskset -cp <cpu_list> <pid> |

## 未启动进程（启动命令模板）
\`taskset -c <cpu_list> <command>\` 或 \`numactl -N <n> -m <n> <command>\`

## 执行顺序与注意事项
...
```

---

### Step 4：实施绑核策略

**动作**：
1. 按 Step 3 生成的命令**逐条执行**（对已运行进程用 taskset；对未启动进程由用户或脚本按启动模板执行）。
2. **验证**：对已设置绑核的进程执行 `taskset -p <pid>` 或查看 `/proc/<pid>/status` 中的 `Cpus_allowed`/`Mems_allowed`，确认与策略一致。
3. 某条命令失败时：记录失败命令与错误信息，继续其余命令；最后在 Step 5 报告中汇总失败项。

---

### Step 5：输出优化后结果

**动作**：按下方「优化结果报告模板」汇总绑核前状态、已执行策略、绑核后验证结果及失败项；若有绑核前后指标可填「性能对比」节。

**输出**：优化结果报告（markdown），作为本次技能交付物。

**优化结果报告模板**：

```markdown
# 推理绑核优化结果报告

## 绑核前
- 热点进程列表：（同 Step 2）
- CPU/NUMA 状态摘要：（若有采集）

## 已执行绑核策略
- 命令列表及执行结果（成功/失败）

## 绑核后验证
| 进程/PID | 预期 CPU/NUMA | 实际（taskset/proc） | 是否一致 |
|----------|---------------|----------------------|----------|
| ...      | ...           | ...                  | 是/否    |

## 失败项（若有）
- 命令、错误信息

## 性能对比（可选）
- 绑核前后指标（由用户或监控提供）
```

---

## 术语与一致性

全文统一使用：**业务拓扑**、**热点进程**、**绑核策略**、**实施/验证**。与 ANUMA 的「A+K 资源亲和隔离优化」表述对齐。

---

## 可后续扩展

- 在 `scripts/` 下添加脚本封装拓扑 API 调用与解析（见 reference.md）。
- 若需回滚绑核，在实施前保存原始亲和性，并在 reference 中补充恢复命令规范。
