---
name: inference-core-binding-optimization
description: Collects business topology via external API, combines AI inference framework info for hotspot process identification and system state analysis, generates and applies CPU/NUMA core-binding strategy with verification. Use when the user mentions business topology, core binding, inference optimization, hotspot processes, taskset, numactl, or ANUMA inference optimization.
---

# 推理绑核优化

实现「采集业务拓扑 → 热点与状态分析 → 生成绑核策略 → 实施绑核 → 输出优化结果」的完整工作流。拓扑来自外部 API（点、边、属性），框架信息来自对话或网页，绑核由 agent 执行并验证。

<!-- 详细 API 约定、绑核命令与报告结构见 [reference.md](reference.md)。 -->

---

## 何时使用

- 用户提及业务拓扑、绑核、推理优化、热点进程（线程）、taskset、numactl 或 ANUMA 推理优化。
- 需要根据进程（线程）树与关系图做热点识别并生成/实施 CPU/NUMA 绑核策略时。

---

## 前置与配置

<!-- - **拓扑 API**：base URL 与认证（如 Bearer token、API Key）由用户在对话中提供，或从环境变量读取（如 `ANUMA_TOPOLOGY_API_URL`、`ANUMA_TOPOLOGY_API_KEY`）。若 API 返回格式与 reference 中的点/边/属性模板不一致，由用户补充说明。 -->
- **环境**：目标为 Linux；需具备 `taskset`、`numactl`、`npu-smi`,`curl`、`jq`（用于解析 API 响应）。绑核与验证在目标机器上执行。

---

## 五步工作流

### Step 1：采集系统业务拓扑

<!-- **输入**：拓扑 API 的 base URL、认证方式（对话或环境变量/配置）。

**动作**：
1. 调用外部 API 获取进程（线程）树与关系图（GET 或 POST 按实际 API 约定）。
2. 解析响应为**点（nodes）、边（edges）、属性（attributes）**三部分：点即进程（线程）/实体（至少含 id，可选 pid、name、type）；边即关系（source、target，可选 type）；属性为图级或节点级附加信息。
3. 将结构化拓扑保存为本地 JSON 或保留在上下文中，供 Step 2 使用。

**输出**：结构化拓扑数据（点、边、属性）。若 API 字段名与 reference 示例不同，做字段映射并注明。 -->

**动作** 使用`scripts/get_topology.py` 读取拓扑信息。

**输出**：全面的拓扑信息

---

### Step 2：推理相关热点进程（线程）识别

**输入**：Step 1 的拓扑数据 + 「AI 推理框架额外信息」。

**框架信息获取方式（二选一或组合）**：
- **普通文本输入**：从用户对话中抽取框架名、模型名、QPS、已知热点进程（线程）名、角色（推理主进程、线程/预处理/辅助）等。
- **网页信息抓取**：用户提供 URL 时，使用 MCP 或可用工具抓取该 URL 内容，提炼与推理部署、绑核建议、推荐 CPU/NUMA 相关的关键信息，整理为结构化摘要。

**补充信息**：vLLM官方文档分析，vLLM的LLM Engine在系统层的进程（线程）架构设计如下：
关键组件进程（线程）架构
1. LLMEngine与AsyncLLMEngine：
   - LLMEngine是同步接口，通过EngineCoreClient与后端通信
   - AsyncLLMEngine是异步接口，专为在线服务设计，使用AsyncMPClient
2. Worker进程模型：
   - 采用"一个进程控制一个加速器设备"的模型
   - 每个Worker负责一个GPU或其他加速器设备
3. 进程间通信机制：
   - 基于ZMQ(ZeroMQ)实现消息传递，使用ROUTE

**动作**：
1. 结合拓扑中的点、边与属性，识别与推理相关的**业务进程（线程）**和**相关设备**。
2. 按下方「状态分析报告模板」输出**推理业务进程（线程）列表**。

**输出**：热点进程（线程）列表。

**状态分析报告模板**：

```markdown
# 系统状态分析报告

## 业务热点进程（线程）列表
| PID | 进程（线程）名 | 角色/依据 |
|-----|--------|-----------|
| ... | ...    | ...       |

```

---

### Step 3：系统瓶颈分析

**输入**：Step 2 的推理关键拓扑。

**动作**：
1. 使用系统只读命令做**系统状态验证与摘要**：
   - `npu-smi info -t topo` 查看NPU的卡和NUMA的拓扑亲和
   - `lscpu`（CPU/NUMA 拓扑）查看系统资源拓扑
   - `top -bn1` 或 `ps`（进程（线程） CPU 占用）、`cat /proc/loadavg`（负载）
   - `perf` 采集LLC-load/LLC-load-misses 的数目
   - `taskset -p` 采集指定进程（线程）的CPU亲和信息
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

---

### Step 4：生成绑核策略

**输入**：Step 2 的热点进程（线程）列表与系统状态分析报告。

**动作**：根据热点进程（线程）、潜在瓶颈分析，为每个关键**线程**给出 CPU 亲和性（taskset）或 NUMA 绑定（numactl）建议。输出可执行命令列表及执行顺序。

**输出**：可执行的绑核命令列表 + 适用 PID/进程（线程）名 + 执行顺序与注意事项。

**绑核策略输出模板**：

```markdown
# 绑核策略

## 已运行进程（线程）
| 进程（线程）/PID | 建议命令 |
|----------|----------|
| ...      | taskset -cp <cpu_list> <pid> |

## 执行顺序与注意事项
...
```

---

### Step 5：实施绑核策略

**动作**：
1. 按 Step 3 生成的命令**逐条执行**（对已运行进程（线程）用 taskset）。
2. **验证**：对已设置绑核的进程（线程）执行 `taskset -p <pid>` 或查看 `/proc/<pid>/status` 中的 `Cpus_allowed`/`Mems_allowed`，确认与策略一致。
3. 某条命令失败时：记录失败命令与错误信息，继续其余命令；最后在 Step 5 报告中汇总失败项。

---

### Step 6：输出优化后结果

**动作**：按下方「优化结果报告模板」汇总绑核前状态、已执行策略、绑核后验证结果及失败项；若有绑核前后指标可填「性能对比」节。

**输出**：优化结果报告（markdown），作为本次技能交付物。

**优化结果报告模板**：

```markdown
# 推理绑核优化结果报告

## 绑核前
- 热点进程（线程）列表：（同 Step 2）
- CPU/NUMA 状态摘要：（若有采集）

## 已执行绑核策略
- 命令列表及执行结果（成功/失败）

## 绑核后验证
| 进程（线程）/PID | 预期 CPU/NUMA | 实际（taskset/proc） | 是否一致 |
|----------|---------------|----------------------|----------|
| ...      | ...           | ...                  | 是/否    |

## 失败项（若有）
- 命令、错误信息

## 性能对比（可选）
- 绑核前后指标（由用户或监控提供）
```

---

## 术语与一致性

全文统一使用：**业务拓扑**、**热点进程（线程）**、**绑核策略**、**实施/验证**。与 ANUMA 的「A+K 资源亲和隔离优化」表述对齐。

---

## 可后续扩展

- 在 `scripts/` 下添加脚本封装拓扑 API 调用与解析（见 reference.md）。
- 若需回滚绑核，在实施前保存原始亲和性，并在 reference 中补充恢复命令规范。
