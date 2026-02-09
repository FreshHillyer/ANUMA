#!/bin/bash
docker exec vllm_test-hubin sh -c "cd /workspace/vllm-ascend; bash benchmarks/scripts/run-performance-benchmarks.sh"