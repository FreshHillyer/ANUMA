# 推理绑核优化 Skill 参考

## 拓扑 API 约定

拓扑数据通过外部 API 获取。API 的 base URL 与认证方式由用户在对话中提供，或从环境变量/配置读取（如 `ANUMA_TOPOLOGY_API_URL`、`ANUMA_TOPOLOGY_API_KEY`）。

### 响应结构（模板）

API 返回的「进程树 + 关系图」采用**点（节点）、边（关系）、属性**三部分，便于后续热点识别与绑核策略生成。格式可先按以下简单模板，后续按实际 API 补充细化。

- **点（nodes）**：每个节点表示一个进程或实体。
  - 至少包含：`id`（唯一标识，如 PID 或业务 ID）、可选 `pid`、`name`、`type`（如 process/service）。
  - 可扩展：`cpu_usage`、`numa_node`、`cmdline` 等。

- **边（edges）**：表示节点间关系（如父子进程、调用关系）。
  - 至少包含：`source`、`target`（节点 id），可选 `type`（如 parent_child、depends_on）。

- **属性（attributes）**：图级或节点级附加信息（可选）。
  - 如：`collect_time`、`host`、或节点上的 `role`（inference/data_preprocess 等）。

### 请求示例

```bash
# GET（若 API 为 GET）
curl -s -H "Authorization: Bearer YOUR_TOKEN" "$ANUMA_TOPOLOGY_API_URL/topology"

# 或 POST（若需请求体）
curl -s -X POST -H "Content-Type: application/json" -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{}' "$ANUMA_TOPOLOGY_API_URL/topology"
```

### 响应示例（点、边、属性）

```json
{
  "nodes": [
    { "id": "p1", "pid": 12345, "name": "python", "type": "process" },
    { "id": "p2", "pid": 12346, "name": "worker", "type": "process" }
  ],
  "edges": [
    { "source": "p1", "target": "p2", "type": "parent_child" }
  ],
  "attributes": {
    "collect_time": "2025-02-02T10:00:00Z",
    "host": "node01"
  }
}
```

若实际 API 字段名不同（如 vertices/links），agent 在解析时做字段映射即可；用户可在对话中补充实际结构。

### 拓扑获取脚本（Python）

Skill 提供脚本 [scripts/fetch_topology.py](scripts/fetch_topology.py)，将拓扑获取抽象为统一入口，**输出格式固定为约定 JSON**（点、边、属性）。

**环境变量**：
- `ANUMA_TOPOLOGY_API_URL`（必填，未设时脚本退出）：拓扑 API 地址。
- `ANUMA_TOPOLOGY_API_KEY`（可选）：Bearer token 或 API Key，用于请求头 `Authorization: Bearer <key>`。

**用法**：
```bash
# 请求真实 API，输出到标准输出
export ANUMA_TOPOLOGY_API_URL=https://api.example.com/topology
export ANUMA_TOPOLOGY_API_KEY=your_token
python scripts/fetch_topology.py > topology.json

# 不请求 API，输出示例 JSON（用于本地验证）
python scripts/fetch_topology.py --demo
python scripts/fetch_topology.py --demo -o topology.json

# 指定输出文件、请求方法
python scripts/fetch_topology.py -o topology.json --method POST
```

**输出 JSON 规定**：与上文响应示例一致，顶层键为 `nodes`、`edges`、`attributes`；若上游 API 使用 vertices/links 等，脚本内部会做字段映射后输出约定结构。仅依赖 Python 标准库（urllib、json）。

---

## 绑核命令与验证

### taskset（CPU 亲和性）

- 查看进程当前 CPU 亲和性：`taskset -p <pid>` 或 `taskset -cp <pid>`
- 设置已运行进程的亲和性：`taskset -p <mask> <pid>` 或 `taskset -cp <cpu_list> <pid>`
- 在启动时绑定：`taskset -c <cpu_list> <command>`
- CPU 列表示例：`0-3,8` 表示 CPU 0,1,2,3,8

### numactl（NUMA 绑定）

- 查看 NUMA 拓扑：`numactl -H`
- 在启动时绑定到指定 NUMA 节点：`numactl -N <node> -m <node> <command>`
- 绑定到节点 0 的 CPU：`numactl -N 0 -m 0 <command>`
- 对已运行进程无法用 numactl 修改，需在进程启动时指定。

### 验证绑定是否生效

- **taskset**：执行 `taskset -p <pid>`，查看输出中的 `current affinity list` 或 mask。
- **/proc**：读取 `cat /proc/<pid>/status`，查看 `Cpus_allowed` 和 `Mems_allowed`（对应 NUMA 节点）。
- 对比 Step 3 生成的策略中的预期 CPU/NUMA，确认一致。

### 执行顺序与注意事项

- 对**已运行进程**：仅能使用 `taskset -p` 修改 CPU 亲和性；NUMA 内存策略对已运行进程可用 `numactl` 的 `--membind` 等需结合具体环境。
- 对**未启动进程**：在启动命令前加 `taskset -c <cpu_list>` 或 `numactl -N <n> -m <n>`，生成启动命令模板供用户或脚本执行。
- 执行失败时：记录该条命令与错误信息，继续其余命令，最后在优化结果报告中汇总失败项。

---

## 报告与策略结构说明

### 系统状态分析报告（Step 2 输出）

- **业务热点进程列表**：PID、进程名、角色（推理主进程/数据预处理/辅助）、简要依据。
- **系统状态摘要**：CPU 核数、NUMA 节点数、当前负载简要描述（可来自 `lscpu`、`top -bn1`、`/proc/loadavg` 等只读命令）。

### 绑核策略输出（Step 3 输出）

- **可执行命令列表**：每行一条 `taskset` 或 `numactl` 命令，附适用 PID 或进程名。
- **执行顺序**：若有依赖（如先主进程后 worker），注明顺序。
- **启动命令模板**：对未启动进程，给出带 `taskset`/`numactl` 的完整启动命令示例。

### 优化结果报告（Step 5 输出）

- **绑核前**：热点进程列表、当时 CPU/NUMA 状态摘要（若有采集）。
- **绑核策略**：已执行的命令列表。
- **绑核后**：每个关键进程的验证结果（亲和性/NUMA 是否符合预期）。
- **失败项**：未成功执行的命令及错误信息。
- **性能对比**（可选）：若用户提供或可获取绑核前后指标，在此节填写。

---

可后续在 `scripts/` 下添加脚本封装拓扑 API 调用与解析，便于重试与统一错误处理。
