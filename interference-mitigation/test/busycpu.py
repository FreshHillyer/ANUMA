# CPU压力干扰源脚本（按NUMA节点和CPU范围）

#!/usr/bin/env python3
"""
CPU Stress Generator - NUMA-aware
在指定的NUMA节点上对指定范围的CPU核心施加高压力

用法:
    # 对NUMA节点0上的CPU 0-7施加压力
    python3 cpu_stress.py --numa 0 --cpus 0-7

    # 对NUMA节点1上的所有CPU施加压力
    python3 cpu_stress.py --numa 1

    # 指定离散的CPU核心
    python3 cpu_stress.py --cpus 0,2,4,6

    # 指定压力持续时间（秒），默认无限
    python3 cpu_stress.py --numa 0 --cpus 0-3 --duration 60

    # 指定压力类型
    python3 cpu_stress.py --numa 0 --cpus 0-3 --mode mixed
"""

import os
import sys
import time
import signal
import argparse
import math
import multiprocessing
from pathlib import Path
from typing import List, Set, Optional


# ─────────────────────────────────────────────
# NUMA 拓扑发现
# ─────────────────────────────────────────────

def get_numa_nodes() -> dict:
    """读取系统NUMA拓扑，返回 {numa_id: set(cpu_ids)}"""
    numa_base = Path("/sys/devices/system/node")
    nodes = {}

    if not numa_base.exists():
        # 没有NUMA信息，把所有CPU归到node 0
        total = os.cpu_count() or 1
        nodes[0] = set(range(total))
        return nodes

    for node_dir in sorted(numa_base.iterdir()):
        name = node_dir.name
        if not name.startswith("node"):
            continue
        try:
            node_id = int(name[4:])
        except ValueError:
            continue

        cpulist_path = node_dir / "cpulist"
        if cpulist_path.exists():
            cpulist_str = cpulist_path.read_text().strip()
            nodes[node_id] = parse_cpu_range(cpulist_str)

    return nodes


def parse_cpu_range(spec: str) -> Set[int]:
    """
    解析CPU范围字符串，如 '0-3,8-11' -> {0,1,2,3,8,9,10,11}
    也支持单个CPU，如 '0,2,4'
    """
    cpus = set()
    if not spec:
        return cpus

    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            start, end = part.split("-", 1)
            cpus.update(range(int(start), int(end) + 1))
        else:
            cpus.add(int(part))
    return cpus


def print_numa_topology(nodes: dict):
    """打印NUMA拓扑信息"""
    print("=" * 60)
    print("  NUMA 拓扑信息")
    print("=" * 60)
    for node_id in sorted(nodes.keys()):
        cpu_list = sorted(nodes[node_id])
        # 压缩显示
        ranges = compress_cpu_list(cpu_list)
        print(f"  NUMA Node {node_id}: CPUs [{ranges}]  (共 {len(cpu_list)} 核)")
    print("=" * 60)


def compress_cpu_list(cpus: List[int]) -> str:
    """将CPU列表压缩为范围字符串: [0,1,2,3,8,9] -> '0-3,8-9'"""
    if not cpus:
        return ""
    cpus = sorted(cpus)
    ranges = []
    start = cpus[0]
    end = cpus[0]

    for c in cpus[1:]:
        if c == end + 1:
            end = c
        else:
            ranges.append(f"{start}-{end}" if start != end else str(start))
            start = end = c
    ranges.append(f"{start}-{end}" if start != end else str(start))
    return ",".join(ranges)


# ─────────────────────────────────────────────
# 压力负载函数（每个Worker进程执行）
# ─────────────────────────────────────────────

def stress_worker(cpu_id: int, mode: str, duration: Optional[float], ready_event):
    """
    在指定CPU核心上运行压力负载

    Args:
        cpu_id: 要绑定的CPU核心ID
        mode: 压力类型 - 'integer', 'float', 'mixed', 'memory', 'branch'
        duration: 持续时间（秒），None表示无限
        ready_event: 同步事件，用于通知主进程已就绪
    """
    # 绑定到指定CPU核心
    try:
        os.sched_setaffinity(0, {cpu_id})
    except OSError as e:
        print(f"  [!] 无法绑定到 CPU {cpu_id}: {e}", file=sys.stderr)
        return

    # 验证绑定
    actual = os.sched_getaffinity(0)
    if actual != {cpu_id}:
        print(f"  [!] CPU {cpu_id} 亲和性设置异常: {actual}", file=sys.stderr)

    # 设置最高调度优先级（尽力而为）
    try:
        os.nice(-20)
    except PermissionError:
        pass

    ready_event.set()

    # 根据模式选择负载函数
    if mode == "integer":
        _stress_integer(duration)
    elif mode == "float":
        _stress_float(duration)
    elif mode == "memory":
        _stress_memory(duration)
    elif mode == "branch":
        _stress_branch(duration)
    else:  # mixed - 默认，综合压力最高
        _stress_mixed(duration)


def _stress_integer(duration: Optional[float]):
    """纯整数运算压力 - 对ALU施压"""
    deadline = time.monotonic() + duration if duration else None
    x = 0
    while True:
        # 大量整数运算，避免被优化
        for _ in range(1000000):
            x += 1
            x ^= 0xDEADBEEF
            x = (x * 1103515245 + 12345) & 0xFFFFFFFF
            x = x % 2147483647
            x = x | (x >> 16)
            x = x ^ (x << 5)
        if deadline and time.monotonic() >= deadline:
            break


def _stress_float(duration: Optional[float]):
    """浮点运算压力 - 对FPU施压"""
    deadline = time.monotonic() + duration if duration else None
    x = 1.0000001
    while True:
        for _ in range(500000):
            x = math.sin(x) * math.cos(x) + math.sqrt(abs(x) + 1.0)
            x = math.log(abs(x) + 1.0) * math.exp(min(x, 10.0))
            x = math.tan(x) + math.atan(x)
            x = (x * x + 1.0) / (abs(x) + 1.0)
        if deadline and time.monotonic() >= deadline:
            break


def _stress_memory(duration: Optional[float]):
    """内存访问压力 - 对缓存和内存总线施压"""
    deadline = time.monotonic() + duration if duration else None
    # 分配一个大数组，超出L3 cache
    size = 64 * 1024 * 1024  # 64MB
    buf = bytearray(size)
    stride = 4096  # 按页步进，制造cache miss

    while True:
        for i in range(0, size, stride):
            buf[i] = (buf[i] + 1) & 0xFF
            # 随机跳跃访问
            j = (i * 2654435761) % size
            buf[j] = (buf[j] ^ 0xAA) & 0xFF
        if deadline and time.monotonic() >= deadline:
            break


def _stress_branch(duration: Optional[float]):
    """分支预测压力 - 制造大量不可预测的分支"""
    import random
    deadline = time.monotonic() + duration if duration else None
    rng = random.Random(42)
    x = 0

    while True:
        for _ in range(1000000):
            r = rng.random()
            if r < 0.5:
                x += 1
            else:
                x -= 1
            if (x & 0xFF) > 128:
                x ^= 0xFF
            else:
                x = (x << 1) | 1
        if deadline and time.monotonic() >= deadline:
            break


def _stress_mixed(duration: Optional[float]):
    """
    混合压力 - 综合施压（默认模式）
    整数 + 浮点 + 内存访问，产生最高CPU占用
    """
    deadline = time.monotonic() + duration if duration else None

    # 小型内存区域用于cache抖动
    buf = bytearray(4 * 1024 * 1024)  # 4MB
    buf_len = len(buf)

    ix = 0
    fx = 1.0
    idx = 0

    while True:
        for _ in range(200000):
            # 整数运算
            ix = (ix * 1103515245 + 12345) & 0xFFFFFFFF
            ix ^= (ix >> 16)

            # 浮点运算
            fx = math.sin(fx + 0.1) * 2.7 + math.sqrt(abs(fx) + 1.0)

            # 内存访问
            idx = (idx + (ix & 0xFFF)) % buf_len
            buf[idx] = (buf[idx] + 1) & 0xFF

        if deadline and time.monotonic() >= deadline:
            break


# ─────────────────────────────────────────────
# 主控制逻辑
# ─────────────────────────────────────────────

class StressController:
    """管理所有压力Worker进程"""

    def __init__(self):
        self.workers: List[multiprocessing.Process] = []
        self._shutdown = False

    def launch(self, target_cpus: List[int], mode: str, duration: Optional[float]):
        """启动压力测试"""

        print(f"\n🔥 启动压力测试")
        print(f"   目标CPU: [{compress_cpu_list(target_cpus)}]")
        print(f"   压力模式: {mode}")
        print(f"   持续时间: {duration}s" if duration else "   持续时间: 无限 (Ctrl+C 停止)")
        print()

        events = []
        for cpu_id in sorted(target_cpus):
            ready = multiprocessing.Event()
            events.append(ready)
            p = multiprocessing.Process(
                target=stress_worker,
                args=(cpu_id, mode, duration, ready),
                name=f"stress-cpu{cpu_id}",
                daemon=True,
            )
            p.start()
            self.workers.append(p)
            print(f"   ✓ Worker PID={p.pid} -> CPU {cpu_id}")

        # 等待所有worker就绪
        for ev in events:
            ev.wait(timeout=5)

        print(f"\n🔥 所有 {len(self.workers)} 个Worker已启动，CPU压力已施加！")
        if not duration:
            print("   按 Ctrl+C 停止...\n")

    def wait(self):
        """等待所有worker结束"""
        try:
            for w in self.workers:
                w.join()
        except KeyboardInterrupt:
            self.shutdown()

    def shutdown(self):
        """终止所有worker"""
        if self._shutdown:
            return
        self._shutdown = True
        print("\n\n⏹  正在停止所有压力Worker...")
        for w in self.workers:
            if w.is_alive():
                w.terminate()
        for w in self.workers:
            w.join(timeout=3)
            if w.is_alive():
                w.kill()
        print("✅ 所有Worker已停止。")


def resolve_target_cpus(args, numa_nodes: dict) -> List[int]:
    """根据命令行参数解析目标CPU列表"""

    all_system_cpus = set()
    for cpus in numa_nodes.values():
        all_system_cpus.update(cpus)

    target = set()

    # 如果指定了NUMA节点
    if args.numa is not None:
        if args.numa not in numa_nodes:
            print(f"错误: NUMA节点 {args.numa} 不存在。可用节点: {sorted(numa_nodes.keys())}")
            sys.exit(1)
        target = set(numa_nodes[args.numa])

    # 如果指定了CPU范围
    if args.cpus:
        specified = parse_cpu_range(args.cpus)

        # 验证CPU存在
        invalid = specified - all_system_cpus
        if invalid:
            print(f"警告: 以下CPU不存在，已忽略: {sorted(invalid)}")
            specified -= invalid

        if args.numa is not None:
            # 如果同时指定了NUMA和CPU，取交集
            target = target & specified
            if not target:
                print(f"错误: 指定的CPU [{args.cpus}] 不在NUMA节点 {args.numa} 上。")
                print(f"       NUMA {args.numa} 的CPU: [{compress_cpu_list(sorted(numa_nodes[args.numa]))}]")
                sys.exit(1)
        else:
            target = specified

    # 如果什么都没指定
    if not target:
        if args.numa is not None:
            target = set(numa_nodes[args.numa])
        else:
            print("错误: 请至少指定 --numa 或 --cpus 参数。")
            sys.exit(1)

    return sorted(target)


def main():
    parser = argparse.ArgumentParser(
        description="NUMA感知的CPU压力生成器 - 将指定CPU核心打满",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s --numa 0                       # 对NUMA 0上所有CPU施压
  %(prog)s --numa 0 --cpus 0-7            # 对NUMA 0上CPU 0-7施压
  %(prog)s --cpus 0,2,4,6,8-11            # 对指定CPU施压
  %(prog)s --numa 1 --mode float          # 浮点运算压力
  %(prog)s --numa 0 --cpus 0-3 -d 60      # 施压60秒后自动停止
  %(prog)s --list                          # 仅显示NUMA拓扑信息
        """,
    )
    parser.add_argument("--numa", "-n", type=int, default=None,
                        help="目标NUMA节点ID")
    parser.add_argument("--cpus", "-c", type=str, default=None,
                        help="CPU范围，如 '0-7' 或 '0,2,4,6' 或 '0-3,8-11'")
    parser.add_argument("--mode", "-m", type=str, default="mixed",
                        choices=["integer", "float", "mixed", "memory", "branch"],
                        help="压力类型 (默认: mixed)")
    parser.add_argument("--duration", "-d", type=float, default=None,
                        help="持续时间（秒），默认无限运行")
    parser.add_argument("--list", "-l", action="store_true",
                        help="仅列出NUMA拓扑信息后退出")

    args = parser.parse_args()

    # 发现NUMA拓扑
    numa_nodes = get_numa_nodes()
    print_numa_topology(numa_nodes)

    if args.list:
        sys.exit(0)

    if args.numa is None and args.cpus is None:
        parser.print_help()
        sys.exit(1)

    # 解析目标CPU
    target_cpus = resolve_target_cpus(args, numa_nodes)

    if not target_cpus:
        print("错误: 没有可用的目标CPU。")
        sys.exit(1)

    # 启动压力测试
    ctrl = StressController()

    # 注册信号处理
    def signal_handler(sig, frame):
        ctrl.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    ctrl.launch(target_cpus, args.mode, args.duration)
    ctrl.wait()

    if not ctrl._shutdown:
        ctrl.shutdown()


if __name__ == "__main__":
    main()