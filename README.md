# ANUMA

本项目通过大语言模型实现 A+K 资源亲和隔离优化。

## Cursor Skill：推理绑核优化

项目内提供 Skill `.cursor/skills/inference-core-binding-optimization`，用于：

- 通过外部 API 采集业务拓扑（点、边、属性）
- 结合对话或网页中的 AI 推理框架信息，做热点进程识别与系统状态分析
- 生成并实施 CPU/NUMA 绑核策略并验证，输出优化结果报告

**前置条件**：拓扑 API 地址与认证（可由对话或环境变量提供）、Linux 环境、`taskset`/`numactl`（可选）/`curl`/`jq` 可用。


{
  "nodes": [
    {
      "entity_namespace": "local",
      "entity_type": "ProcessEntity",
      "details": {},
      "pid": 176969
    },
    {
      "entity_namespace": "local",
      "entity_type": "ProcessEntity",
      "details": {},
      "pid": 176982
    },
    {
      "entity_namespace": "local",
      "entity_type": "ProcessEntity",
      "details": {},
      "pid": 176996
    },
    {
      "entity_namespace": "local",
      "entity_type": "ProcessEntity",
      "details": {},
      "pid": 177119
    },
    {
      "entity_namespace": "local",
      "entity_type": "SocketEntity",
      "details": {},
      "socket_type": "TCP",
      "socket_addr": "127.0.0.1",
      "socket_port": 36466,
      "socket_thread": null,
      "socket_process": null
    },
    {
      "entity_namespace": "local",
      "entity_type": "SocketEntity",
      "details": {},
      "socket_type": "TCP",
      "socket_addr": "127.0.0.1",
      "socket_port": 36474,
      "socket_thread": null,
      "socket_process": null
    },
    {
      "entity_namespace": "local",
      "entity_type": "SocketEntity",
      "details": {},
      "socket_type": "TCP",
      "socket_addr": "127.0.0.1",
      "socket_port": 46849,
      "socket_thread": null,
      "socket_process": null
    }
  ],
  "edges": [
    {
      "edge_type": "BelongEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 36466,
          "socket_thread": null,
          "socket_process": null
        },
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176982
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 36466,
        "socket_thread": null,
        "socket_process": null
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176982
      }
    },
    {
      "edge_type": "BelongEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 36474,
          "socket_thread": null,
          "socket_process": null
        },
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176996
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 36474,
        "socket_thread": null,
        "socket_process": null
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176996
      }
    },
    {
      "edge_type": "BelongEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 46849,
          "socket_thread": null,
          "socket_process": null
        },
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176969
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 46849,
        "socket_thread": null,
        "socket_process": null
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176969
      }
    },
    {
      "edge_type": "BelongEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 46849,
          "socket_thread": null,
          "socket_process": null
        },
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 177119
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 46849,
        "socket_thread": null,
        "socket_process": null
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 177119
      }
    },
    {
      "edge_type": "OwnEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176969
        },
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 46849,
          "socket_thread": null,
          "socket_process": null
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176969
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 46849,
        "socket_thread": null,
        "socket_process": null
      }
    },
    {
      "edge_type": "OwnEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176982
        },
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 36466,
          "socket_thread": null,
          "socket_process": null
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176982
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 36466,
        "socket_thread": null,
        "socket_process": null
      }
    },
    {
      "edge_type": "OwnEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176996
        },
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 36474,
          "socket_thread": null,
          "socket_process": null
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176996
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 36474,
        "socket_thread": null,
        "socket_process": null
      }
    },
    {
      "edge_type": "OwnEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 177119
        },
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 46849,
          "socket_thread": null,
          "socket_process": null
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 177119
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 46849,
        "socket_thread": null,
        "socket_process": null
      }
    },
    {
      "edge_type": "SocketEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176969
        },
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 36466,
          "socket_thread": null,
          "socket_process": null
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176969
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 36466,
        "socket_thread": null,
        "socket_process": null
      },
      "connection_type": "TCP",
      "data_flow": {
        "data_size": 15,
        "packets_cnt": 1
      }
    },
    {
      "edge_type": "SocketEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176982
        },
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 46849,
          "socket_thread": null,
          "socket_process": null
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176982
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 46849,
        "socket_thread": null,
        "socket_process": null
      },
      "connection_type": "TCP",
      "data_flow": {
        "data_size": 38,
        "packets_cnt": 2
      }
    },
    {
      "edge_type": "SocketEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 176996
        },
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 46849,
          "socket_thread": null,
          "socket_process": null
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 176996
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 46849,
        "socket_thread": null,
        "socket_process": null
      },
      "connection_type": "TCP",
      "data_flow": {
        "data_size": 38,
        "packets_cnt": 2
      }
    },
    {
      "edge_type": "SocketEdge",
      "weight": null,
      "nodes": [
        {
          "entity_namespace": "local",
          "entity_type": "ProcessEntity",
          "details": {},
          "pid": 177119
        },
        {
          "entity_namespace": "local",
          "entity_type": "SocketEntity",
          "details": {},
          "socket_type": "TCP",
          "socket_addr": "127.0.0.1",
          "socket_port": 36474,
          "socket_thread": null,
          "socket_process": null
        }
      ],
      "source_node": {
        "entity_namespace": "local",
        "entity_type": "ProcessEntity",
        "details": {},
        "pid": 177119
      },
      "target_node": {
        "entity_namespace": "local",
        "entity_type": "SocketEntity",
        "details": {},
        "socket_type": "TCP",
        "socket_addr": "127.0.0.1",
        "socket_port": 36474,
        "socket_thread": null,
        "socket_process": null
      },
      "connection_type": "TCP",
      "data_flow": {
        "data_size": 15,
        "packets_cnt": 1
      }
    }
  ]
}