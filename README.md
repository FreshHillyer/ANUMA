# ANUMA

通过大语言模型实现 **A+K 资源亲和隔离优化**：在提供关键 PID/TID 及角色后，完成系统信息采集、瓶颈分析、绑核策略生成与实施，输出优化结果报告。

---

## 功能概览

- **系统信息采集**：NPU/CPU 拓扑、进程-NPU 映射、CPU 亲和、内存分布、Cache 使用等
- **瓶颈分析**：拓扑亲和、Cache 竞争、跨 NUMA 通信、绑核分布、内存压力
- **绑核策略**：生成基于 `taskset` / `numactl` 的可执行脚本
- **实施与验证**：执行绑核并校验结果

---

## 项目结构

```
ANUMA/
├── config/
│   └── load_command.yaml    # 打流命令，采集前维持业务压力
├── scripts/
│   ├── collect_system_info.py   # 系统信息采集（NPU/CPU 拓扑、亲和、内存等）
│   ├── get_topology.py          # 拓扑获取
│   └── bindcore.sh              # 生成的绑核脚本（由 Skill 输出）
├── reference/
│   └── bindcore.sh          # 绑核脚本参考
├── bottleneck.md            # 瓶颈分析要点
├── SKILL.md                 # 推理绑核优化 Skill 详细说明
└── README.md
```

---

## Cursor Skill：推理绑核优化

项目内提供 Skill `.cursor/skills/inference-core-binding-optimization`，用于：

1. **输入关键 PID/TID 及作用**：整理为关键进程（线程）列表
2. **收集系统信息**：打流 + 调用 `collect_system_info.py` 采集 NPU/CPU 拓扑、亲和、内存等
3. **瓶颈分析**：依据 `bottleneck.md` 分析拓扑亲和、Cache、通信、绑核分布等问题
4. **生成绑核策略**：输出可执行 `bindcore.sh` 脚本
5. **实施绑核**：执行绑核、验证并输出优化结果报告

**适用场景**：绑核、推理优化、热点进程（线程）、taskset、numactl、ANUMA 等。

---

## 前置条件

- **环境**：Linux
- **工具**：`taskset`、`curl`、`jq`；`numactl`（可选）
- **拓扑 API**：拓扑地址与认证（可由对话或环境变量提供）
- **配置**：编辑 `config/load_command.yaml` 中的 `load_command`，用于采集前打流以维持业务压力

---

## 配置说明

`config/load_command.yaml` 中的 `load_command` 会在采集系统信息前约 20 秒启动，以保持采集期间有业务压力。示例：

```yaml
load_command: 'docker exec vllm_test-hubin sh -c "cd /workspace/vllm-ascend; bash benchmarks/scripts/run-performance-benchmarks.sh"'
```

按实际环境修改该命令。

---

## 使用方式

1. 使用 Cursor 打开项目，确保已启用 `inference-core-binding-optimization` Skill
2. 提供关键 **PID/TID** 及各自**角色**（如主推理进程、Worker、算子下发线程等）
3. 按 Skill 工作流依次完成：采集 → 瓶颈分析 → 生成策略 → 实施绑核 → 验证

详细工作流与模板见 [SKILL.md](SKILL.md)。



### npu-smi info -t topo
```
NPU0       NPU1       NPU2       NPU3       NPU4       NPU5       NPU6       NPU7       CPU Affinity
NPU0       X          HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       144-167
NPU1       HCCS       X          HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       144-167
NPU2       HCCS       HCCS       X          HCCS       HCCS       HCCS       HCCS       HCCS       96-119
NPU3       HCCS       HCCS       HCCS       X          HCCS       HCCS       HCCS       HCCS       96-119
NPU4       HCCS       HCCS       HCCS       HCCS       X          HCCS       HCCS       HCCS       0-23
NPU5       HCCS       HCCS       HCCS       HCCS       HCCS       X          HCCS       HCCS       0-23
NPU6       HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       X          HCCS       48-71
NPU7       HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       X          48-71


+---------------------------+---------------+----------------------------------------------------+
| NPU     Chip              | Process id    | Process name             | Process memory(MB)      |
+===========================+===============+====================================================+
| No running processes found in NPU 0                                                            |
+===========================+===============+====================================================+
| No running processes found in NPU 1                                                            |
+===========================+===============+====================================================+
| No running processes found in NPU 2                                                            |
+===========================+===============+====================================================+
| No running processes found in NPU 3                                                            |
+===========================+===============+====================================================+
| 4       0                 | 3060225       | python3                  | 59365                   |
+===========================+===============+====================================================+
| 5       0                 | 3060450       | python3                  | 57677                   |
+===========================+===============+====================================================+
| 6       0                 | 3060451       | python3                  | 57681                   |
+===========================+===============+====================================================+
| 7       0                 | 3060452       | python3                  | 57681                   |
+===========================+===============+====================================================+


NUMA:                   
  NUMA node(s):         8
  NUMA node0 CPU(s):    0-23
  NUMA node1 CPU(s):    24-47
  NUMA node2 CPU(s):    48-71
  NUMA node3 CPU(s):    72-95
  NUMA node4 CPU(s):    96-119
  NUMA node5 CPU(s):    120-143
  NUMA node6 CPU(s):    144-167
  NUMA node7 CPU(s):    168-191