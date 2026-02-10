#!/usr/bin/env python3
"""
Collect interference candidates and resource pressure (NUMA memory, CPU load, etc.).
Only when pressure is high does sharing CPU/NUMA with key processes cause real interference.
Output: pressure (loadavg, numa_memory per node, n_cpus, key_cpus, key_numa_nodes, per_cpu_util) + candidates.
Usage: python3 collect_interference.py [--exclude-pid pid,...] [--key-tid tid,...] [--md] [--top N]
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional, List, Set


def run_cmd(cmd, timeout=10):
    """Run command, return (stdout, stderr, ok)."""
    if isinstance(cmd, str):
        cmd = cmd.split()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "").strip(), (r.stderr or "").strip(), r.returncode == 0
    except Exception:
        return "", "", False


def _read_proc_field(path: Path, field: str) -> Optional[str]:
    """Read field value from /proc file (format 'Field: value')."""
    if not path.exists():
        return None
    try:
        for line in path.read_text().splitlines():
            if line.startswith(field + ":"):
                return line.split(":", 1)[-1].strip()
        return None
    except Exception:
        return None


def get_all_processes_top_by_cpu(top_n: Optional[int] = None):
    """Get processes with pid, pcpu, psr, comm. If top_n, return top N by %cpu."""
    # ps -eo pid,pcpu,psr,comm --no-headers
    out, _, ok = run_cmd(["ps", "-eo", "pid,pcpu,psr,comm", "--no-headers"], timeout=5)
    if not ok or not out:
        return []
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        try:
            pid = int(parts[0])
            pcpu = float(parts[1].replace(",", "."))
            psr = int(parts[2]) if parts[2].isdigit() else None
            comm = parts[3] if len(parts) > 3 else ""
            rows.append({"pid": pid, "pcpu": pcpu, "psr": psr, "comm": comm})
        except (ValueError, IndexError):
            continue
    if top_n is not None and top_n > 0:
        rows.sort(key=lambda x: x["pcpu"], reverse=True)
        rows = rows[:top_n]
    return rows


def get_cpus_allowed(pid: int) -> Optional[str]:
    """Read Cpus_allowed from /proc/<pid>/status."""
    return _read_proc_field(Path(f"/proc/{pid}/status"), "Cpus_allowed")


def get_io_bytes(pid: int):
    """Read read_bytes, write_bytes from /proc/<pid>/io. Returns dict or None."""
    p = Path(f"/proc/{pid}/io")
    if not p.exists():
        return None
    out = {}
    try:
        for line in p.read_text().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                v = v.strip()
                if v.isdigit():
                    out[k.strip()] = int(v)
        return out if out else None
    except Exception:
        return None


def get_numa_node_from_status(pid: int) -> Optional[str]:
    """Read Mems_allowed from /proc/<pid>/status (memory node mask)."""
    return _read_proc_field(Path(f"/proc/{pid}/status"), "Mems_allowed")


def get_ctxt_switches(pid: int) -> Optional[dict]:
    """Read voluntary_ctxt_switches and nonvoluntary_ctxt_switches from /proc/<pid>/status.
    nonvoluntary = 强制调度切换（被内核抢占、被迫离开 CPU），高值表示与关键进程争抢同一核时易造成调度抖动。"""
    p = Path(f"/proc/{pid}/status")
    if not p.exists():
        return None
    out = {}
    try:
        for line in p.read_text().splitlines():
            if line.startswith("voluntary_ctxt_switches:"):
                out["voluntary_ctxt_switches"] = int(line.split(":", 1)[-1].strip())
            elif line.startswith("nonvoluntary_ctxt_switches:"):
                out["nonvoluntary_ctxt_switches"] = int(line.split(":", 1)[-1].strip())
        return out if out else None
    except (ValueError, OSError):
        return None


# ---------------------------------------------------------------------------
# Resource pressure (NUMA memory, CPU load) — only high pressure causes real interference
# ---------------------------------------------------------------------------


def get_loadavg():
    """Parse /proc/loadavg -> { load_1m, load_5m, load_15m }."""
    p = Path("/proc/loadavg")
    if not p.exists():
        return None
    try:
        parts = p.read_text().split()
        if len(parts) < 3:
            return None
        return {
            "load_1m": float(parts[0]),
            "load_5m": float(parts[1]),
            "load_15m": float(parts[2]),
        }
    except (ValueError, OSError):
        return None


def get_n_cpus():
    """Total number of CPUs (for normalizing loadavg)."""
    p = Path("/proc/cpuinfo")
    if p.exists():
        try:
            return sum(1 for line in p.read_text().splitlines() if line.strip().startswith("processor"))
        except OSError:
            pass
    out, _, ok = run_cmd(["nproc"], timeout=2)
    if ok and out and out.strip().isdigit():
        return int(out.strip())
    return None


def get_numa_memory_pressure():
    """Per-NUMA-node memory: total_kb, free_kb, used_kb, used_pct. High used_pct = memory pressure."""
    base = Path("/sys/devices/system/node")
    if not base.exists():
        return None
    result = {}
    for node_dir in sorted(base.iterdir()):
        if not node_dir.is_dir() or not node_dir.name.startswith("node"):
            continue
        m = re.match(r"node(\d+)", node_dir.name)
        if not m:
            continue
        node_id = int(m.group(1))
        meminfo = node_dir / "meminfo"
        if not meminfo.exists():
            continue
        total_kb = free_kb = None
        try:
            for line in meminfo.read_text().splitlines():
                if "MemTotal:" in line:
                    total_kb = int(line.split()[1])
                elif "MemFree:" in line:
                    free_kb = int(line.split()[1])
                if total_kb is not None and free_kb is not None:
                    break
        except (ValueError, OSError):
            continue
        if total_kb is None or total_kb == 0:
            continue
        if free_kb is None:
            free_kb = 0
        used_kb = total_kb - free_kb
        used_pct = round(100.0 * used_kb / total_kb, 1)
        result[f"node_{node_id}"] = {
            "total_kb": total_kb,
            "free_kb": free_kb,
            "used_kb": used_kb,
            "used_pct": used_pct,
        }
    return result if result else None


def get_cpu_idle_mpstat():
    """System-wide avg %idle from mpstat (if available). Low idle = CPU pressure."""
    out, _, ok = run_cmd(["mpstat", "1", "1"], timeout=5)
    if not ok or not out:
        return None
    for line in out.splitlines():
        if line.strip().startswith("Average:"):
            parts = line.split()
            if len(parts) >= 2:
                try:
                    return {"avg_idle_pct": round(float(parts[-1].replace(",", ".")), 2)}
                except ValueError:
                    pass
            break
    return None


def get_key_thread_cpus(key_tids: List[int]) -> Set[int]:
    """Get current CPU for each key thread from /proc/<tid>/stat (field 39 = processor)."""
    cpus = set()
    for tid in key_tids:
        p = Path(f"/proc/{tid}/stat")
        if not p.exists():
            continue
        try:
            raw = p.read_text().strip()
            # comm is (parentheses); rest follows. Field 39 (1-based) = index 38 after ') '
            r = raw.rfind(")")
            if r == -1:
                continue
            rest = raw[r + 2 :].split()
            if len(rest) > 36 and rest[36].isdigit():
                cpus.add(int(rest[36]))
        except (OSError, ValueError):
            continue
    return cpus


def get_numa_node_for_cpu(cpu: int) -> Optional[int]:
    """Read /sys/devices/system/cpu/cpu<N>/node_id. Returns None if not found."""
    path = Path(f"/sys/devices/system/cpu/cpu{cpu}/node_id")
    if not path.exists():
        return None
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def get_key_numa_nodes(key_cpus: Set[int]) -> Set[int]:
    """Map key CPUs to their NUMA node IDs."""
    nodes = set()
    for c in key_cpus:
        n = get_numa_node_for_cpu(c)
        if n is not None:
            nodes.add(n)
    return nodes


def get_per_cpu_util_mpstat():
    """Per-CPU %idle from mpstat -P ALL 1 1. Returns { cpu_id: %idle }; 100-idle = util. Low idle on a core = pressure on that core."""
    out, _, ok = run_cmd(["mpstat", "-P", "ALL", "1", "1"], timeout=8)
    if not ok or not out:
        return None
    result = {}
    for line in out.splitlines():
        if not line.strip().startswith("Average:"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        # Second column is CPU: "all" or number
        cpu_str = parts[1].strip()
        if cpu_str == "all":
            continue
        if not cpu_str.isdigit():
            continue
        cpu_id = int(cpu_str)
        try:
            idle = float(parts[-1].replace(",", "."))
            result[cpu_id] = round(idle, 2)
        except (ValueError, IndexError):
            continue
    return result if result else None


def collect_pressure(key_tids: Optional[List[int]] = None):
    """Collect NUMA memory pressure, CPU load, n_cpus. If key_tids given, add key_cpus, key_numa_nodes, per_cpu_util."""
    pressure = {}
    loadavg = get_loadavg()
    if loadavg:
        pressure["loadavg"] = loadavg
    n_cpus = get_n_cpus()
    if n_cpus is not None:
        pressure["n_cpus"] = n_cpus
        if loadavg:
            # load per core: if > ~0.8, CPU is under pressure (system-wide average — do not rely on this alone for key CPUs)
            pressure["load_per_core_1m"] = round(loadavg["load_1m"] / n_cpus, 3)
    numa_mem = get_numa_memory_pressure()
    if numa_mem:
        pressure["numa_memory"] = numa_mem
    mpstat_idle = get_cpu_idle_mpstat()
    if mpstat_idle:
        pressure["cpu_idle"] = mpstat_idle

    if key_tids:
        key_cpus = get_key_thread_cpus(key_tids)
        if key_cpus:
            pressure["key_cpus"] = sorted(key_cpus)
            key_numa = get_key_numa_nodes(key_cpus)
            if key_numa:
                pressure["key_numa_nodes"] = sorted(key_numa)
        per_cpu = get_per_cpu_util_mpstat()
        if per_cpu is not None:
            pressure["per_cpu_idle_pct"] = {k: per_cpu[k] for k in sorted(per_cpu.keys())}
            if key_cpus:
                pressure["key_cpu_idle_pct"] = {c: per_cpu.get(c) for c in sorted(key_cpus) if c in per_cpu}

    return pressure


def collect_candidates(exclude_pids=None, top_n=None, include_io=True):
    """Collect candidate processes with CPU, affinity, optional NUMA, optional I/O."""
    exclude_pids = set(exclude_pids or [])
    rows = get_all_processes_top_by_cpu(top_n=top_n)
    candidates = []
    for r in rows:
        pid = r["pid"]
        if pid in exclude_pids:
            continue
        cpus_allowed = get_cpus_allowed(pid)
        mems_allowed = get_numa_node_from_status(pid)
        rec = {
            "pid": pid,
            "comm": r["comm"],
            "pcpu": r["pcpu"],
            "psr": r["psr"],
            "cpus_allowed": cpus_allowed,
            "mems_allowed": mems_allowed,
        }
        ctxt = get_ctxt_switches(pid)
        if ctxt:
            rec["nonvoluntary_ctxt_switches"] = ctxt.get("nonvoluntary_ctxt_switches")
            rec["voluntary_ctxt_switches"] = ctxt.get("voluntary_ctxt_switches")
        if include_io:
            io = get_io_bytes(pid)
            if io:
                rec["io"] = {k: v for k, v in io.items() if k in ("read_bytes", "write_bytes", "rchar", "wchar")}
        candidates.append(rec)
    return candidates


def to_md(pressure, candidates):
    """Format pressure + candidates as Markdown."""
    lines = []
    if pressure:
        lines.append("## Resource pressure (only high pressure implies real interference)")
        lines.append("")
        if pressure.get("loadavg"):
            la = pressure["loadavg"]
            lines.append(f"- loadavg: 1m={la['load_1m']}, 5m={la['load_5m']}, 15m={la['load_15m']}")
        if pressure.get("n_cpus"):
            lines.append(f"- n_cpus: {pressure['n_cpus']}")
        if pressure.get("load_per_core_1m") is not None:
            lines.append(f"- load_per_core (1m): {pressure['load_per_core_1m']} (system **average** — do not rely alone; check key CPUs below)")
        if pressure.get("cpu_idle"):
            lines.append(f"- cpu avg idle %: {pressure['cpu_idle'].get('avg_idle_pct')} (system-wide; key-CPU pressure may differ)")
        if pressure.get("key_cpus") is not None:
            lines.append(f"- **key_cpus** (where key threads run): {pressure['key_cpus']}")
        if pressure.get("key_numa_nodes") is not None:
            lines.append(f"- **key_numa_nodes**: {pressure['key_numa_nodes']}")
        if pressure.get("key_cpu_idle_pct"):
            lines.append("- **key CPU idle %** (low = pressure on key thread's core — serious even if system avg is idle):")
            for cpu, idle in sorted(pressure["key_cpu_idle_pct"].items()):
                if idle is not None:
                    util = round(100 - idle, 1)
                    lines.append(f"  - CPU {cpu}: idle={idle}% → util≈{util}%")
        elif pressure.get("per_cpu_idle_pct") and pressure.get("key_cpus"):
            lines.append("- **key CPU idle %** (from per_cpu_idle_pct):")
            for c in pressure["key_cpus"]:
                idle = pressure["per_cpu_idle_pct"].get(c)
                if idle is not None:
                    lines.append(f"  - CPU {c}: idle={idle}%")
        if pressure.get("numa_memory"):
            lines.append("- numa_memory (used_pct per node; high on **key_numa_nodes** = memory/bandwidth pressure for key threads):")
            key_nodes = set(pressure.get("key_numa_nodes") or [])
            for node, v in sorted(pressure["numa_memory"].items()):
                m = re.search(r"\d+", node)
                node_id = int(m.group()) if m else -1
                mark = " ← key" if node_id in key_nodes else ""
                lines.append(f"  - {node}: used_pct={v['used_pct']}%, used_kb={v['used_kb']}{mark}")
        lines.append("")
    if not candidates:
        lines.append("No candidate processes.")
        return "\n".join(lines) + "\n"
    lines.append("## Candidate processes")
    lines.append("| PID | comm | %cpu | psr | nonvol_switches | Cpus_allowed | Mems_allowed |")
    lines.append("|-----|------|------|-----|-----------------|---------------|--------------|")
    for c in candidates:
        cpus = (c.get("cpus_allowed") or "")[:20]
        mems = (c.get("mems_allowed") or "")[:12]
        nv = c.get("nonvoluntary_ctxt_switches")
        nv_str = str(nv) if nv is not None else ""
        lines.append(f"| {c['pid']} | {c['comm'][:20]} | {c['pcpu']} | {c.get('psr') or ''} | {nv_str} | {cpus} | {mems} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Collect resource pressure (NUMA/CPU) and interference candidate processes.")
    ap.add_argument("--exclude-pid", type=str, default="", help="Comma-separated PIDs to exclude (e.g. key inference PIDs).")
    ap.add_argument("--key-tid", type=str, default="", help="Comma-separated key thread TIDs; report key_cpus, key_numa_nodes, per_cpu/key_cpu idle.")
    ap.add_argument("--md", action="store_true", help="Output Markdown table instead of JSON.")
    ap.add_argument("--top", type=int, default=None, help="Only output top N processes by %%cpu (default: all).")
    ap.add_argument("--no-io", action="store_true", help="Do not read /proc/<pid>/io (faster).")
    args = ap.parse_args()

    exclude = set()
    if args.exclude_pid:
        for s in args.exclude_pid.split(","):
            s = s.strip()
            if s.isdigit():
                exclude.add(int(s))

    key_tids = []
    if args.key_tid:
        for s in args.key_tid.split(","):
            s = s.strip()
            if s.isdigit():
                key_tids.append(int(s))

    pressure = collect_pressure(key_tids=key_tids if key_tids else None)
    candidates = collect_candidates(exclude_pids=exclude, top_n=args.top, include_io=not args.no_io)

    if args.md:
        print(to_md(pressure, candidates))
    else:
        out = {"pressure": pressure, "candidates": candidates}
        print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
