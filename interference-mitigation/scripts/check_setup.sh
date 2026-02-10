#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

check_cmd() { command -v "$1" >/dev/null 2>&1; }

# Parse command line arguments
CHECK_ONLY=false
for arg in "$@"; do
    case "$arg" in
        --check-only)
            CHECK_ONLY=true
            ;;
        --help)
            echo "Usage: $0 [--check-only]"
            echo "  --check-only  Only check environment, don't install or fix"
            echo "  --help        Show this help message"
            exit 0
            ;;
    esac
done

install_deps() {
  echo "[INFO] Installing eBPF dependencies..."
  local os_id
  os_id="$(. /etc/os-release 2>/dev/null && echo "${ID:-}")"
  case "$os_id" in
    ubuntu|debian)
      sudo apt install -y clang llvm libbpf-dev pkg-config zlib1g-dev libelf-dev >/dev/null 2>&1
      ;;
    centos|rhel|rocky|almalinux|openeuler|euleros)
      sudo yum install -y clang llvm libbpf-devel pkgconfig zlib-devel elfutils-libelf-devel >/dev/null 2>&1
      ;;
    *)
      echo "[ERROR] Unknown distro. Install deps manually:"
      echo "  apt install -y clang llvm libbpf-dev pkg-config zlib1g-dev libelf-dev"
      echo "  yum install -y clang llvm libbpf-devel pkgconfig zlib-devel elfutils-libelf-devel"
      return 1
      ;;
  esac
}

install_anansi() {
  check_cmd uv || { echo "[ERROR] uv not found. Install uv first."; return 1; }
  echo "[INFO] Installing anansi package..."
  uv pip install "${ROOT_DIR}/resources/anansi-"*.whl >/dev/null 2>&1
}

verify_anansi_build() {
  # Check if verification output contains "success" for all binaries
  local output
  output="$(anansi-build --verify --log-level REPORT 2>&1)"
  if echo "$output" | grep -q '"status": "not exists"'; then
    return 1
  fi
  return 0
}

# Quick check function for --check-only mode
quick_check() {
  if ! check_cmd anansi || ! check_cmd anansi-build; then
    echo "[CHECK] anansi or anansi-build command not found"
    return 1
  fi
  
  if ! verify_anansi_build; then
    echo "[CHECK] eBPF binaries verification failed"
    return 1
  fi
  
  echo "[CHECK] Environment ready"
  return 0
}

main() {
  cd "${ROOT_DIR}"

  # Handle --check-only mode
  if [ "$CHECK_ONLY" = true ]; then
    if quick_check; then
      return 0
    else
      return 1
    fi
  fi

  # Original setup loop
  while true; do
    if check_cmd anansi && check_cmd anansi-build; then
      if verify_anansi_build; then
        echo "[OK] Environment ready"
        return 0
      fi
      echo "[INFO] Rebuilding eBPF binaries..."
      anansi-build -f --log-level REPORT >/dev/null 2>&1 || true
      continue
    fi

    install_anansi && continue
    install_deps || return 1
  done
}

main "$@"
