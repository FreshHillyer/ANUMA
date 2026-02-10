#!/usr/bin/env bash
set -euo pipefail

# topology-perception-and-bottleneck-discovery wrapper script
# Implements "profile first, setup only if needed" pattern
# Usage: check_setup_and_run_profile [anansi arguments...]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

# Default anansi arguments if none provided
DEFAULT_ARGS=("--offline" "--duration" "10" "--log-level" "REPORT" "--config" "${ROOT_DIR}/resources/config.json")

# Function to check if command exists
check_cmd() { command -v "$1" >/dev/null 2>&1; }

# Function to detect environment errors from anansi output
detect_env_error() {
    local output="$1"
    # Look for common environment/installation errors
    echo "$output" | grep -q -i -E "(command not found|not installed|no such file|eBPF|verify|not exists|missing|error.*install|error.*dependency)"
}

# Function to run quick environment check
quick_env_check() {
    if ! check_cmd anansi || ! check_cmd anansi-build; then
        echo "[INFO] anansi or anansi-build command not found"
        return 1
    fi
    
    # Quick verification without verbose output
    if ! anansi-build --verify --log-level ERROR 2>&1 | grep -q '"status": "not exists"'; then
        echo "[INFO] Environment appears ready"
        return 0
    else
        echo "[INFO] Environment verification failed"
        return 1
    fi
}

# Function to run setup if needed
run_setup_if_needed() {
    echo "[INFO] Checking environment..."
    
    if quick_env_check; then
        echo "[OK] Environment ready, no setup needed"
        return 0
    fi
    
    echo "[INFO] Environment not ready, running setup..."
    
    # Run the setup script
    if bash "${SCRIPT_DIR}/check_setup.sh"; then
        echo "[OK] Setup completed successfully"
        return 0
    else
        echo "[ERROR] Setup failed"
        return 1
    fi
}

# Main execution
main() {
    cd "${ROOT_DIR}"
    
    # Use provided arguments or defaults
    local anansi_args=("${@:-${DEFAULT_ARGS[@]}}")
    
    echo "[INFO] Starting topology profiling with: anansi ${anansi_args[*]}"
    
    # First, try to run anansi directly
    if check_cmd anansi; then
        echo "[INFO] Attempting direct profiling..."
        
        # Capture output to detect environment errors
        local output
        if output=$(anansi "${anansi_args[@]}" 2>&1); then
            echo "[SUCCESS] Profiling completed successfully without setup"
            echo "$output"
            return 0
        else
            local exit_code=$?
            echo "[INFO] anansi exited with code $exit_code"
            
            # Check if it's an environment error
            if detect_env_error "$output"; then
                echo "[INFO] Detected environment issue: $output"
                # Run setup and retry
            else
                echo "[ERROR] Profiling failed with non-environment error:"
                echo "$output"
                return $exit_code
            fi
        fi
    else
        echo "[INFO] anansi command not found"
    fi
    
    # Environment issue detected or command not found - run setup
    if ! run_setup_if_needed; then
        echo "[ERROR] Failed to setup environment"
        return 1
    fi
    
    # Retry profiling after setup
    echo "[INFO] Retrying profiling after setup..."
    if anansi "${anansi_args[@]}"; then
        echo "[SUCCESS] Profiling completed successfully after setup"
        return 0
    else
        local exit_code=$?
        echo "[ERROR] Profiling failed even after setup"
        return $exit_code
    fi
}

# Run main function with all arguments
main "$@"