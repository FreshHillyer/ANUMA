#!/bin/bash
# Vllm-ascend Core Affinity Optimization Script

# Worker 1 (PID: 3060225) -> NUMA Node 0 (NPU 4)
# 主线程: CPU 0,4,8,12 (分离核心以减少缓存竞争)
taskset -cp 0,4,8,12 3060225
# acl_thread: CPU 16
taskset -cp 16 3061059
# release_thread: CPU 20
taskset -cp 20 3061060

# Worker 2 (PID: 3060450) -> NUMA Node 1 (NPU 5, 原在Node 0)
# 迁移到Node 1以避免与Worker 1竞争
numactl -m 1 -N 1 taskset -cp 24,28,32,36 3060450
taskset -cp 40 3061055
taskset -cp 44 3061056
# 内存迁移到Node 1
migratepages 3060450 all 1

# Worker 3 (PID: 3060451) -> NUMA Node 2 (NPU 6)
# 主线程: CPU 48,52,56,60
taskset -cp 48,52,56,60 3060451
# acl_thread: CPU 64
taskset -cp 64 3061057
# release_thread: CPU 68
taskset -cp 68 3061058

# Worker 4 (PID: 3060452) -> NUMA Node 3 (NPU 7, 原在Node 2)
# 迁移到Node 3以避免与Worker 3竞争
numactl -m 3 -N 3 taskset -cp 72,76,80,84 3060452
taskset -cp 88 3061062
taskset -cp 92 3061063
# 内存迁移到Node 3
migratepages 3060452 all 3