#!/usr/bin/env python3
"""
从外部 API 获取业务拓扑，输出约定 JSON 格式（点、边、属性）。

用法:
  环境变量:
    ANUMA_TOPOLOGY_API_URL  必填，拓扑 API 地址（如 https://api.example.com/topology）
    ANUMA_TOPOLOGY_API_KEY  可选，Bearer token 或 API Key
  输出: 标准输出为 JSON，包含 nodes, edges, attributes

  示例:
    export ANUMA_TOPOLOGY_API_URL=https://api.example.com/topology
    export ANUMA_TOPOLOGY_API_KEY=your_token
    python fetch_topology.py > topology.json

  若未配置 API 或加 --demo，则输出示例 JSON 便于本地验证。
"""

import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


# 约定输出 JSON 结构：点、边、属性
def default_demo_output():
    return {
        "nodes": [
            {"id": "p1", "pid": 12345, "name": "python", "type": "process"},
            {"id": "p2", "pid": 12346, "name": "worker", "type": "process"},
        ],
        "edges": [
            {"source": "p1", "target": "p2", "type": "parent_child"},
        ],
        "attributes": {
            "collect_time": "2025-02-02T10:00:00Z",
            "host": "node01",
        },
    }


# 将外部 API 可能使用的别名映射为约定字段名
FIELD_MAP = {
    "nodes": ["nodes", "vertices", "processes"],
    "edges": ["edges", "links", "relations"],
    "attributes": ["attributes", "meta", "metadata"],
}


def normalize_topology(raw: dict) -> dict:
    """把 API 返回的拓扑归一化为约定格式：nodes, edges, attributes。"""
    out = {"nodes": [], "edges": [], "attributes": {}}

    for out_key, candidates in FIELD_MAP.items():
        for c in candidates:
            if c in raw and raw[c] is not None:
                val = raw[c]
                if out_key == "attributes" and isinstance(val, dict):
                    out[out_key] = val
                elif out_key != "attributes" and isinstance(val, list):
                    out[out_key] = val
                break

    return out


def fetch_topology(url: str, token: str | None, method: str = "GET") -> dict:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = Request(url, headers=headers, method=method)
    if method == "POST":
        req.data = b"{}"
        req.add_header("Content-Type", "application/json")

    with urlopen(req, timeout=30) as resp:
        body = resp.read().decode()
    return json.loads(body)


def main():
    parser = argparse.ArgumentParser(description="获取业务拓扑并输出约定 JSON（点、边、属性）")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="不请求 API，直接输出示例 JSON，用于本地验证",
    )
    parser.add_argument(
        "-o", "--output",
        metavar="FILE",
        help="写入文件而非标准输出",
    )
    parser.add_argument(
        "--method",
        choices=["GET", "POST"],
        default="GET",
        help="请求方法，默认 GET",
    )
    args = parser.parse_args()

    if args.demo:
        data = default_demo_output()
    else:
        url = os.environ.get("ANUMA_TOPOLOGY_API_URL")
        if not url or not url.strip():
            print("ANUMA_TOPOLOGY_API_URL 未设置。使用 --demo 可输出示例 JSON。", file=sys.stderr)
            sys.exit(1)
        token = os.environ.get("ANUMA_TOPOLOGY_API_KEY", "").strip() or None
        try:
            raw = fetch_topology(url, token, method=args.method)
            data = normalize_topology(raw)
        except (HTTPError, URLError) as e:
            print(f"请求拓扑 API 失败: {e}", file=sys.stderr)
            sys.exit(2)
        except json.JSONDecodeError as e:
            print(f"API 返回非合法 JSON: {e}", file=sys.stderr)
            sys.exit(3)

    out = json.dumps(data, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(out)
    else:
        print(out)


if __name__ == "__main__":
    main()
