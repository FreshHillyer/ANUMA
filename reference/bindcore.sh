#!/bin/bash
# Vllm-ascend推理绑核优化脚本
# 目标：优化4个Worker的CPU亲和性，确保每个Worker绑定到正确的NPU NUMA节点

# Worker 1 (193855) -> NPU 0 -> NUMA 6 (CPU 144-167)
# Worker 2 (193856) -> NPU 1 -> NUMA 7 (CPU 168-191)
# Worker 3 (193857) -> NPU 2 -> NUMA 4 (CPU 96-119)
# Worker 4 (193858) -> NPU 3 -> NUMA 4 (CPU 96-119)

echo "=== 开始执行Vllm-ascend推理绑核优化 ==="
echo ""

# Worker 1: PID 193855 -> NPU 0
# 绑定到 NUMA 6 的CPU 144-147 (4 cores)
echo "优化 Worker 1 (PID 193855) - NPU 0"
echo "绑定主线程到 CPU 144-147"
taskset -cp 144-147 193855
echo "绑定 acl_thread (TID 194522) 到 CPU 148"
taskset -cp 148 194522
echo "绑定 release_thread (TID 194524) 到 CPU 149"
taskset -cp 149 194524
echo ""

# Worker 2: PID 193856 -> NPU 1
# 绑定到 NUMA 7 的CPU 168-171 (4 cores)
echo "优化 Worker 2 (PID 193856) - NPU 1"
echo "绑定主线程到 CPU 168-171"
taskset -cp 168-171 193856
echo "绑定 acl_thread (TID 194618) 到 CPU 172"
taskset -cp 172 194618
echo "绑定 release_thread (TID 194619) 到 CPU 173"
taskset -cp 173 194619
echo ""

# Worker 3: PID 193857 -> NPU 2
# 绑定到 NUMA 4 的CPU 96-99 (4 cores)
echo "优化 Worker 3 (PID 193857) - NPU 2"
echo "绑定主线程到 CPU 96-99"
taskset -cp 96-99 193857
echo "绑定 acl_thread (TID 194674) 到 CPU 100"
taskset -cp 100 194674
echo "绑定 release_thread (TID 194675) 到 CPU 101"
taskset -cp 101 194675
echo ""

# Worker 4: PID 193858 -> NPU 3
# 绑定到 NUMA 5 的CPU 120-123 (4 cores)
echo "优化 Worker 4 (PID 193858) - NPU 3"
echo "绑定主线程到 CPU 120-123"
taskset -cp 120-123 193858
echo "绑定 acl_thread (TID 194635) 到 CPU 124"
taskset -cp 124 194635
echo "绑定 release_thread (TID 194636) 到 CPU 125"
taskset -cp 125 194636
echo ""

# NUMA内存绑定（可选，谨慎使用）
# 注意：迁移内存可能导致短暂性能下降
echo "NUMA内存绑定（可选）"
echo "Worker 1 迁移内存到 NUMA 6"
migratepages 193855 0-7 6 2>/dev/null || echo "  内存迁移失败或不支持"
echo "Worker 2 迁移内存到 NUMA 7"
migratepages 193856 0-7 7 2>/dev/null || echo "  内存迁移失败或不支持"
echo "Worker 3 迁移内存到 NUMA 4"
migratepages 193857 0-7 4 2>/dev/null || echo "  内存迁移失败或不支持"
echo "Worker 4 迁移内存到 NUMA 5"
migratepages 193858 0-7 5 2>/dev/null || echo "  内存迁移失败或不支持"
echo ""

echo "=== 绑核优化完成 ==="
echo ""
echo "绑核策略总结："
echo "Worker 1 (NPU 0): NUMA 6"
echo "Worker 2 (NPU 1): NUMA 7"
echo "Worker 3 (NPU 2): NUMA 4"
echo "Worker 4 (NPU 3): NUMA 4"
