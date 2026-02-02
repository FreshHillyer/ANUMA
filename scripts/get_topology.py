'''
外部API获取拓扑
'''
import json
def get_topology():
    with open('data/tmp.json', 'r') as f:
        topology = json.load(f)
    return topology

def compress_topology(topology):
    """
    压缩拓扑为适于AI读入的简洁行格式，用字符串描述每个点和边
    返回值：{'nodes': [str, ...], 'edges': [str, ...], 'attributes': dict}
    """
    compressed = {
        'nodes': [],
        'edges': [],
        'attributes': topology.get('attributes', {})
    }
    # 节点压缩为：<type>(<主要标识/属性>)
    for node in topology.get('nodes', []):
        desc = None
        if node.get('entity_type') == 'ProcessEntity':
            desc = f"Process(pid={node.get('pid')})"
        elif node.get('entity_type') == 'SocketEntity':
            desc = f"Socket({node.get('socket_type')}:{node.get('socket_addr')}:{node.get('socket_port')})"
        elif node.get('entity_type') == 'NPUEntity':
            desc = f"NPU(id={node.get('npu_id')})"
        else:
            # 通用兜底
            desc = str({k: v for k, v in node.items() if k not in ('details',)})
        compressed['nodes'].append(desc)

    # 边压缩为：<edge_type>(source→target) [简要其他信息]
    for edge in topology.get('edges', []):
        edge_type = edge.get('edge_type', 'Edge')
        def describe_entity(n):
            if n.get('entity_type') == 'ProcessEntity':
                return f"pid={n.get('pid')}"
            elif n.get('entity_type') == 'SocketEntity':
                return f"{n.get('socket_type')}:{n.get('socket_addr')}:{n.get('socket_port')}"
            elif n.get('entity_type') == 'NPUEntity':
                return f"npu_id={n.get('npu_id')}"
            else:
                return str(n)
        src = describe_entity(edge.get('source_node', {}))
        tgt = describe_entity(edge.get('target_node', {}))
        summary = f"{edge_type}({src}→{tgt})"
        # 采集重要补充信息
        if 'connection_type' in edge or 'data_flow' in edge:
            extras = []
            if edge.get('connection_type'):
                extras.append(edge['connection_type'])
            if edge.get('data_flow'):
                extras.append(f"data={edge['data_flow']}")
            summary += " [" + "; ".join(extras) + "]"
        compressed['edges'].append(summary)
    return compressed

if __name__ == "__main__":
    topology = get_topology()
    compressed_topology = compress_topology(topology)
    print(compressed_topology['edges'])