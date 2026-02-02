# ANUMA

本项目通过大语言模型实现 A+K 资源亲和隔离优化。

## Cursor Skill：推理绑核优化

项目内提供 Skill `.cursor/skills/inference-core-binding-optimization`，用于：

- 通过外部 API 采集业务拓扑（点、边、属性）
- 结合对话或网页中的 AI 推理框架信息，做热点进程识别与系统状态分析
- 生成并实施 CPU/NUMA 绑核策略并验证，输出优化结果报告

**前置条件**：拓扑 API 地址与认证（可由对话或环境变量提供）、Linux 环境、`taskset`/`numactl`（可选）/`curl`/`jq` 可用。
