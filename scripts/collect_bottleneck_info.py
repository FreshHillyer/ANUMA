#!/usr/bin/env python3
"""
单脚本并行采集瓶颈分析所需系统信息，在脚本内对命令输出做 parse，只保留有效结构化信息输出。
用法: python3 collect_bottleneck_info.py <tid> [tid ...] [--md]
输出: JSON 到 stdout（或 --md 输出紧凑 Markdown）
（pid 由 /proc/<tid>/status 的 Tgid 自动解析）
"""
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


def run_cmd(cmd, timeout=10):
    """执行命令，返回 (stdout, stderr, ok)。"""
    if isinstance(cmd, str):
        cmd = cmd.split()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "").strip(), (r.stderr or "").strip(), r.returncode == 0
    except Exception as e:
        return "", str(e), False


# ---------- 采集 + 解析：只保留有效信息 ----------

def _target_key(pid: int, tid: int) -> str:
    return f"{pid}-{tid}"


def _pid_from_tid(tid: int):
    """从 /proc/<tid>/status 的 Tgid 得到 pid；不存在或无法读取则返回 None。"""
    p = Path(f"/proc/{tid}/status")
    if not p.exists():
        return None
    try:
        for line in p.read_text().splitlines():
            if line.startswith("Tgid:"):
                return int(line.split(":", 1)[-1].strip())
        return None
    except Exception:
        return None


def parse_tids(args):
    """
    解析命令行参数为 (pid, tid) 列表。
    输入格式: <tid>（纯数字）；pid 由 /proc/<tid>/status 的 Tgid 自动解析。
    """
    pairs = []
    for a in args:
        s = str(a).strip()
        if not s:
            continue
        if not re.fullmatch(r"\d+", s):
            print(f"忽略非 tid 参数: {a}", file=sys.stderr)
            continue
        tid = int(s)
        pid = _pid_from_tid(tid)
        if pid is None:
            print(f"忽略无效或已退出的 tid: {tid}", file=sys.stderr)
            continue
        pairs.append((pid, tid))
    # 去重但保持顺序
    seen = set()
    uniq = []
    for pid, tid in pairs:
        k = (pid, tid)
        if k not in seen:
            seen.add(k)
            uniq.append(k)
    return uniq


def get_taskset_parsed(pid_tid_pairs):
    """每个 pid-tid 的 CPU 亲和 mask（已解析为有效字段）。支持多种 taskset 输出格式。"""
    out = {}
    for pid, tid in pid_tid_pairs:
        stdout, _, ok = run_cmd(["taskset", "-p", str(tid)], timeout=5)
        mask = None
        if ok and stdout:
            # 常见格式: "current affinity mask: ff" 或 "pid 866's current affinity mask: ff"
            if ":" in stdout:
                part = stdout.split(":", 1)[-1].strip()
                if part and re.match(r"^[0-9a-fA-F,\s]+$", part):
                    mask = part
            if not mask:
                m = re.search(r"[\s:]([0-9a-fA-F][0-9a-fA-F,\s]*)$", stdout)
                if m and re.match(r"^[0-9a-fA-F,\s]+$", m.group(1).strip()):
                    mask = m.group(1).strip()
        out[_target_key(pid, tid)] = mask
    return out


def get_task_cpus_allowed_parsed(pid_tid_pairs):
    """从 /proc/<pid>/task/<tid>/status 读 Cpus_allowed（十六进制 mask）。"""
    out = {}
    for pid, tid in pid_tid_pairs:
        p = Path(f"/proc/{pid}/task/{tid}/status")
        if not p.exists():
            out[_target_key(pid, tid)] = None
            continue
        try:
            for line in p.read_text().splitlines():
                if line.startswith("Cpus_allowed:"):
                    out[_target_key(pid, tid)] = line.split(":", 1)[-1].strip()
                    break
            else:
                out[_target_key(pid, tid)] = None
        except Exception:
            out[_target_key(pid, tid)] = None
    return out


def parse_loadavg(text):
    """解析 /proc/loadavg：只保留 1/5/15 分钟负载。"""
    if not text:
        return None
    parts = text.split()
    if len(parts) >= 3:
        try:
            return {
                "load_1m": float(parts[0]),
                "load_5m": float(parts[1]),
                "load_15m": float(parts[2]),
            }
        except ValueError:
            pass
    return None


def parse_lscpu(text):
    """解析 lscpu 输出：只保留 CPU 数、NUMA 节点数、每核线程、每 socket 核数。"""
    if not text:
        return None
    out = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if key == "CPU(s)":
            try:
                out["cpus"] = int(val)
            except ValueError:
                pass
        elif key == "NUMA node(s)":
            try:
                out["numa_nodes"] = int(val)
            except ValueError:
                pass
        elif key == "Thread(s) per core":
            try:
                out["threads_per_core"] = int(val)
            except ValueError:
                pass
        elif key == "Core(s) per socket":
            try:
                out["cores_per_socket"] = int(val)
            except ValueError:
                pass
    return out if out else None


def parse_numastat(text, pids):
    """解析 numastat -p 输出：每个 PID 在各 NUMA 节点的内存(MB)及总占用。"""
    if not text or not pids:
        return None
    pid_set = {str(p) for p in pids}
    out = {}
    lines = text.strip().split("\n")
    # 典型格式：表头行含 "Node 0" "Node 1"；数据行首列为 PID 或进程名
    header = None
    for i, line in enumerate(lines):
        if "Node" in line and re.search(r"Node\s+\d+", line):
            header = re.findall(r"Node\s*(\d+)", line)
            break
    if not header:
        return None
    # 找每个 pid 对应的行（numastat 有时输出 PID 有时进程名）
    for line in lines:
        parts = line.split()
        if not parts:
            continue
        first = parts[0]
        if first in pid_set or (first.isdigit() and first in pid_set):
            try:
                # 数字列对应各 Node MB
                nums = [float(x) for x in parts[1 : 1 + len(header)] if _is_num(x)]
                if len(nums) == len(header):
                    node_mb = {f"node_{h}_mb": n for h, n in zip(header, nums)}
                    node_mb["total_mb"] = round(sum(nums), 2)
                    out[first] = node_mb
            except (ValueError, IndexError):
                pass
    return out if out else None


def _is_num(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


def get_numastat_parsed(pids):
    """numastat 采集并解析为 per-pid 的 node_mb / total_mb。"""
    if not pids:
        return None
    stdout, _, ok = run_cmd(["numastat", "-p"] + [str(p) for p in pids], timeout=10)
    if not ok or not stdout:
        return None
    return parse_numastat(stdout, pids)


def get_numastat_raw(pid_tid_pairs):
    """
    仅按 PID 用 numastat -p <pid> 查询进程内存分布，直接返回 numastat 原始输出（不做解析）。
    """
    if not pid_tid_pairs:
        return None
    pids = sorted({pid for pid, _ in pid_tid_pairs})
    stdout, _, ok = run_cmd(["numastat", "-p"] + [str(p) for p in pids], timeout=10)
    if not ok or not stdout:
        return None
    return stdout.strip()


def _cpu_to_numa_map():
    """构建 CPU id -> NUMA node id 映射（node_id 或 topology/node_id）。"""
    m = {}
    sys_cpu = Path("/sys/devices/system/cpu")
    if not sys_cpu.exists():
        return m
    for d in sys_cpu.iterdir():
        if not d.name.startswith("cpu") or not d.name[3:].isdigit():
            continue
        cpu_id = int(d.name[3:])
        for node_file in (d / "node_id", d / "topology" / "node_id"):
            if node_file.exists():
                try:
                    m[cpu_id] = int(node_file.read_text().strip())
                except (ValueError, OSError):
                    pass
                break
    return m


def _parse_lscpu_numa_mapping():
    """
    解析 lscpu，得到 NUMA node 到 cpu 列表的映射 {numa_id: set([cpuid, ...])}
    例如: {0: {0,1,2,3}, 1:{4,5,6,7}}
    """
    stdout, _, ok = run_cmd(["lscpu", "-p=CPU,NODE"], timeout=5)
    if not ok or not stdout:
        return {}

    # lscpu -p=CPU,NODE 输出以 "#" 开头为注释
    mapping = {}
    for line in stdout.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split(",")
        if len(fields) != 2:
            continue
        try:
            cpu_id = int(fields[0])
            numa_id = int(fields[1])
            mapping.setdefault(numa_id, set()).add(cpu_id)
        except Exception:
            continue
    return mapping


def get_task_current_cpu_parsed(pid_tid_pairs):
    """
    从 /proc/<pid>/task/<tid>/stat 第 39 字段得到当前 CPU（精确到 CPU id）。
    仅关注指定的 pid-tid 对，不做 NUMA 映射。
    """
    out = {}
    for pid, tid in pid_tid_pairs:
        stat = Path(f"/proc/{pid}/task/{tid}/stat")
        if not stat.exists():
            out[_target_key(pid, tid)] = None
            continue
        try:
            parts = stat.read_text().split()
            if len(parts) >= 39:
                cpu = int(parts[38])
                out[_target_key(pid, tid)] = {"current_cpu": cpu}
            else:
                out[_target_key(pid, tid)] = None
        except Exception:
            out[_target_key(pid, tid)] = None
    return out



def get_ps_parsed(pids):
    """ps 采集指定 PID 的 %cpu、%mem、RSS(MB)，只保留有效数字。"""
    if not pids:
        return None
    # ps -o pid,pcpu,pmem,rss -p pid1,pid2 无表头时数字
    stdout, _, ok = run_cmd(
        ["ps", "-o", "pid,pcpu,pmem,rss", "-p", ",".join(str(p) for p in pids)],
        timeout=5,
    )
    if not ok or not stdout:
        return None
    out = {}
    for line in stdout.strip().split("\n")[1:]:  # 跳过表头
        parts = line.split()
        if len(parts) >= 4:
            try:
                pid, pcpu, pmem, rss = parts[0], parts[1], parts[2], parts[3]
                rss_mb = int(rss) / 1024 if rss.isdigit() else None
                out[pid] = {
                    "pcpu": float(pcpu) if _is_num(pcpu) else None,
                    "pmem": float(pmem) if _is_num(pmem) else None,
                    "rss_mb": round(rss_mb, 2) if rss_mb is not None else None,
                }
            except (ValueError, IndexError):
                pass
    return out if out else None


def get_ps_thread_parsed(pid_tid_pairs):
    """
    线程粒度 ps：优先从 ps -L -p <pid> 里拿指定 tid 的 %cpu/psr。
    说明：不同系统/ps 版本字段不完全一致，尽量做到“能拿到则填，拿不到不报错”。 
    """
    if not pid_tid_pairs:
        return None

    pids = sorted({pid for pid, _ in pid_tid_pairs})
    wanted = {(pid, tid) for pid, tid in pid_tid_pairs}

    # 尽量包含：pid tid pcpu psr（psr=当前运行 CPU，可能用于和 /proc stat 的 cpu 交叉验证）
    stdout, _, ok = run_cmd(
        ["ps", "-L", "-p", ",".join(str(p) for p in pids), "-o", "pid=,tid=,pcpu=,psr="],
        timeout=5,
    )
    if not ok or not stdout:
        return None

    out = {}
    for line in stdout.strip().splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            pid = int(parts[0])
            tid = int(parts[1])
        except Exception:
            continue
        if (pid, tid) not in wanted:
            continue
        pcpu_s = parts[2]
        psr_s = parts[3]
        out[_target_key(pid, tid)] = {
            "pcpu": float(pcpu_s) if _is_num(pcpu_s) else None,
            "psr": int(psr_s) if psr_s.isdigit() else None,
        }
    return out if out else None


def get_npu_smi_topo_parsed():
    """
    npu-smi info -t topo：直接解析为 NPU、NUMA、CPU affinity 亲和性表（最后一列为 CPU affinity）。
    只要有 stdout 就返回，含 npu_topo_raw；解析成功则含 npu_numa_affinity，解析失败也保留原始输出便于排查。
    """
    stdout, _, ok = run_cmd(["npu-smi", "info", "-t", "topo"], timeout=10)
    raw = (stdout or "").strip()
    if not raw:
        return None

    affinity_table = []
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    if len(lines) >= 2:
        header_idx = None
        for idx, line in enumerate(lines):
            if re.search(r"\bnpu\b", line, re.I) and re.search(r"\bnuma\b", line, re.I):
                header_idx = idx
                break
        if header_idx is not None and header_idx + 1 < len(lines):
            header_line = lines[header_idx]
            header_cols = re.split(r"\s{2,}|\t", header_line)
            npu_idx = numa_idx = cpu_affinity_idx = None
            for i, col in enumerate(header_cols):
                c = col.strip().lower()
                if "npu" in c and npu_idx is None:
                    npu_idx = i
                if "numa" in c and numa_idx is None:
                    numa_idx = i
                if ("affinity" in c or "cpu" in c) and cpu_affinity_idx is None:
                    cpu_affinity_idx = i
            if npu_idx is None or numa_idx is None or cpu_affinity_idx is None:
                npu_idx, numa_idx, cpu_affinity_idx = -3, -2, -1
            for line in lines[header_idx + 1 :]:
                if re.search(r"[A-Za-z]", line) and not line.replace(" ", "").replace("-", "").isdigit():
                    continue
                cols = re.split(r"\s{2,}|\t", line)
                if len(cols) < 3:
                    cols = line.split()
                try:
                    npu_id = cols[npu_idx].strip()
                    numa_id = cols[numa_idx].strip()
                    cpu_affinity = cols[cpu_affinity_idx].strip()
                    if npu_id.isdigit() and numa_id.isdigit():
                        affinity_table.append(
                            {"npu_id": int(npu_id), "numa_id": int(numa_id), "cpu_affinity": cpu_affinity}
                        )
                except Exception:
                    pass

    return {"npu_numa_affinity": affinity_table, "npu_topo_raw": raw}


def get_npu_smi_info_parsed():
    """
    npu-smi info：获取完整设备信息并解析 NPU 与 PID 的对应关系。
    返回: {"npu_smi_info_raw": str, "npu_pid_mapping": [{"npu_id": int, "pid": int}, ...]}
    """
    stdout, _, ok = run_cmd(["npu-smi", "info"], timeout=10)
    text = (stdout or "").strip()
    if not text:
        return None

    mapping = []
    # 常见格式1：按块显示，每块有 "NPU 0" / "Card 0" / "card_id 0" 和 "PID 12345" / "Process ID 12345"
    current_npu = None
    for line in text.splitlines():
        line_strip = line.strip()
        # 识别当前 NPU 块：NPU 0, Card 0, card_id 0, Device 0 等
        m_npu = re.search(r"(?:NPU|Card|card_id|Device)\s*[:\s]+(\d+)", line_strip, re.I)
        if m_npu:
            current_npu = int(m_npu.group(1))
        # 识别 PID：PID 12345, Process ID 12345, pid: 12345
        m_pid = re.search(r"(?:PID|Process\s*ID|pid)\s*[:\s]+(\d+)", line_strip, re.I)
        if m_pid and current_npu is not None:
            mapping.append({"npu_id": current_npu, "pid": int(m_pid.group(1))})

    # 常见格式2：表格行，多列含 NPU/Card 与 PID（数字列）
    if not mapping:
        # 表头含 npu/card 和 pid
        lines = text.splitlines()
        header_idx = None
        for i, line in enumerate(lines):
            l = line.strip().lower()
            if ("npu" in l or "card" in l) and "pid" in l:
                header_idx = i
                break
        if header_idx is not None and header_idx + 1 < len(lines):
            header = re.split(r"\s{2,}|\t", lines[header_idx].strip())
            npu_col = pid_col = None
            for j, col in enumerate(header):
                c = col.lower()
                if ("npu" in c or "card" in c or "device" in c) and npu_col is None:
                    npu_col = j
                if "pid" in c and pid_col is None:
                    pid_col = j
            if npu_col is not None and pid_col is not None:
                for line in lines[header_idx + 1 :]:
                    parts = re.split(r"\s{2,}|\t", line.strip())
                    if len(parts) > max(npu_col, pid_col):
                        try:
                            npu_id = int(parts[npu_col].strip())
                            pid = int(parts[pid_col].strip())
                            mapping.append({"npu_id": npu_id, "pid": pid})
                        except (ValueError, IndexError):
                            pass

    return {"npu_smi_info_raw": text, "npu_pid_mapping": mapping} if text else None


def get_mpstat_parsed():
    """mpstat -P ALL 1 1：解析 Average 行的 %idle，只保留摘要。"""
    stdout, _, ok = run_cmd(["mpstat", "-P", "ALL", "1", "1"], timeout=8)
    if not ok or not stdout:
        return None
    # 找 "Average:" 行，最后一列通常为 %idle
    for line in stdout.split("\n"):
        if line.strip().startswith("Average:"):
            parts = line.split()
            if len(parts) >= 2:
                try:
                    idle = float(parts[-1].replace(",", "."))
                    return {"avg_idle_pct": round(idle, 2)}
                except ValueError:
                    pass
            break
    return None


def _parse_perf_llc_text(text):
    """从单次 perf stat 的 stdout+stderr 文本解析 LLC-load / LLC-load-misses 等，返回单条记录 dict。"""
    out = {}
    for m in re.finditer(r"\s*(\d[\d,]*)\s+(LLC-load-misses|LLC-load)(?:\s|#|$)", text):
        num_str = m.group(1).replace(",", "")
        try:
            out[m.group(2)] = int(num_str)
        except ValueError:
            pass
    pct_m = re.search(r"#\s*([\d.]+)\s*%\s*of\s*all\s*LL-cache\s*accesses", text, re.I)
    if pct_m:
        try:
            out["llc_miss_rate_pct"] = float(pct_m.group(1))
        except ValueError:
            pass
    elapsed_m = re.search(r"([\d.]+)\s*seconds\s*time\s*elapsed", text, re.I)
    if elapsed_m:
        try:
            out["time_elapsed_seconds"] = float(elapsed_m.group(1))
        except ValueError:
            pass
    return out if out else None


def get_perf_llc_parsed(pid_tid_pairs):
    """
    按 tid 分别采集：perf stat -e LLC-load,LLC-load-misses -t <tid> sleep 2。
    返回 dict[key] = {LLC-load, LLC-load-misses, llc_miss_rate_pct?, time_elapsed_seconds?}，key 为 pid-tid。
    """
    if not pid_tid_pairs:
        return None
    out = {}
    def one_tid(pid, tid):
        stdout, stderr, ok = run_cmd(
            ["perf", "stat", "-e", "LLC-load,LLC-load-misses", "-t", str(tid), "sleep", "2"],
            timeout=15,
        )
        text = (stdout or "") + "\n" + (stderr or "")
        rec = _parse_perf_llc_text(text) if ok else None
        return _target_key(pid, tid), rec
    with ThreadPoolExecutor(max_workers=min(8, len(pid_tid_pairs))) as ex:
        futures = [ex.submit(one_tid, pid, tid) for pid, tid in pid_tid_pairs]
        for fut in as_completed(futures):
            key, rec = fut.result()
            if rec:
                out[key] = rec
    return out if out else None


def collect_all(pid_tid_pairs):
    """并行采集，全部在脚本内 parse，只保留有效结构化信息。"""
    pid_tid_pairs = [(int(pid), int(tid)) for pid, tid in pid_tid_pairs]
    pids = sorted({pid for pid, _ in pid_tid_pairs})
    result = {
        "pid_tid_pairs": [{"pid": pid, "tid": tid} for pid, tid in pid_tid_pairs],
        "cpu_affinity": None,        # taskset mask per pid-tid
        "cpus_allowed": None,        # /proc task status mask per pid-tid
        "loadavg": None,            # {load_1m, load_5m, load_15m}
        "lscpu": None,              # {cpus, numa_nodes, ...}
        "task_current_cpu": None,   # per pid-tid current_cpu
        "ps_thread": None,          # per pid-tid pcpu/psr
        "numastat_raw": None,      # numastat -p <pid> 原始输出（仅按 pid 查）
        "npu_topo": None,            # npu-smi topo 亲和表
        "npu_smi_info": None,        # npu-smi info 原始输出 + NPU-PID 对应关系
        "mpstat": None,             # avg_idle 或 idle_pct_per_cpu_sample
        "perf_llc": None,            # 按 pid-tid：LLC-load, LLC-load-misses, llc_miss_rate_pct, time_elapsed_seconds
        "errors": [],
    }

    def run_one(name, fn):
        try:
            return name, fn(), None
        except Exception as e:
            return name, None, str(e)

    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = [
            ex.submit(run_one, "taskset", lambda: get_taskset_parsed(pid_tid_pairs)),
            ex.submit(run_one, "cpus_allowed", lambda: get_task_cpus_allowed_parsed(pid_tid_pairs)),
            ex.submit(run_one, "loadavg", lambda: parse_loadavg(Path("/proc/loadavg").read_text() if Path("/proc/loadavg").exists() else "")),
            ex.submit(run_one, "lscpu", lambda: parse_lscpu(run_cmd(["lscpu"], timeout=5)[0])),
            ex.submit(run_one, "task_cpu", lambda: get_task_current_cpu_parsed(pid_tid_pairs)),
            ex.submit(run_one, "ps_thread", lambda: get_ps_thread_parsed(pid_tid_pairs)),
            ex.submit(run_one, "numastat", lambda: get_numastat_raw(pid_tid_pairs)),
            ex.submit(run_one, "npu_topo", get_npu_smi_topo_parsed),
            ex.submit(run_one, "npu_smi_info", get_npu_smi_info_parsed),
            ex.submit(run_one, "mpstat", get_mpstat_parsed),
            ex.submit(run_one, "perf_llc", lambda: get_perf_llc_parsed(pid_tid_pairs)),
        ]
        for fut in as_completed(futures):
            name, data, err = fut.result()
            if err:
                result["errors"].append(f"{name}: {err}")
            elif data is not None:
                if name == "taskset":
                    result["cpu_affinity"] = data
                elif name == "cpus_allowed":
                    result["cpus_allowed"] = data
                elif name == "loadavg":
                    result["loadavg"] = data
                elif name == "lscpu":
                    result["lscpu"] = data
                elif name == "task_cpu":
                    result["task_current_cpu"] = data
                elif name == "ps_thread":
                    result["ps_thread"] = data
                elif name == "numastat":
                    result["numastat_raw"] = data
                elif name == "npu_topo":
                    result["npu_topo"] = data
                elif name == "npu_smi_info":
                    result["npu_smi_info"] = data
                elif name == "mpstat":
                    result["mpstat"] = data
                elif name == "perf_llc":
                    result["perf_llc"] = data

    # taskset 无结果时用 /proc/<pid>/task/<tid>/status 的 Cpus_allowed 回填 cpu_affinity
    if result.get("cpu_affinity") and result.get("cpus_allowed"):
        for k in result["cpu_affinity"]:
            if result["cpu_affinity"][k] is None and result["cpus_allowed"].get(k):
                result["cpu_affinity"][k] = result["cpus_allowed"][k]

    # 去掉全为 None 的 key，减少输出
    result["errors"] = result["errors"] or None
    if result["errors"] is None:
        del result["errors"]
    return {k: v for k, v in result.items() if v is not None}


def to_md(data):
    """转为紧凑 Markdown，只含解析后的有效信息。"""
    lines = ["## 瓶颈信息摘要（已解析）", ""]
    if "pid_tid_pairs" in data:
        pairs = data["pid_tid_pairs"]
        lines.append(
            "- **PID-TID**: "
            + ", ".join(
                f"{p.get('pid')}-{p.get('tid')}"
                for p in pairs
                if p.get("pid") is not None and p.get("tid") is not None
            )
        )
    if "loadavg" in data:
        l = data["loadavg"]
        lines.append(f"- **负载**: 1m={l.get('load_1m')} 5m={l.get('load_5m')} 15m={l.get('load_15m')}")
    if "lscpu" in data:
        lines.append(f"- **CPU 拓扑**: {data['lscpu']}")
    lines.append("")
    if "cpu_affinity" in data:
        lines.append("### CPU 亲和 (taskset)")
        for k, mask in data["cpu_affinity"].items():
            lines.append(f"- {k}: {mask or '-'}")
        lines.append("")
    if "task_current_cpu" in data:
        lines.append("### 线程当前 CPU")
        for k, t in data["task_current_cpu"].items():
            if t:
                lines.append(f"- {k}: cpu={t.get('current_cpu')}")
        lines.append("")
    if "ps_thread" in data:
        lines.append("### 线程占用 (ps -L)")
        for k, u in data["ps_thread"].items():
            lines.append(f"- {k}: %cpu={u.get('pcpu')} psr={u.get('psr')}")
        lines.append("")
    if "numastat_raw" in data:
        lines.append("### 进程内存分布 (numastat -p <pid> 原始输出)")
        lines.append("")
        lines.append("```")
        lines.append(data["numastat_raw"])
        lines.append("```")
        lines.append("")
    if "mpstat" in data:
        lines.append(f"- **mpstat 摘要**: avg_idle_pct={data['mpstat'].get('avg_idle_pct')}%")
    if "perf_llc" in data:
        lines.append("### LLC (perf，按 tid 区分)")
        for key, plc in data["perf_llc"].items():
            parts = [f"LLC-load={plc.get('LLC-load')}", f"LLC-load-misses={plc.get('LLC-load-misses')}"]
            if plc.get("llc_miss_rate_pct") is not None:
                parts.append(f"miss_rate%={plc['llc_miss_rate_pct']}")
            if plc.get("time_elapsed_seconds") is not None:
                parts.append(f"time_elapsed_s={plc['time_elapsed_seconds']}")
            lines.append(f"- **{key}**: " + ", ".join(parts))
        lines.append("")
    if "npu_topo" in data:
        topo = data["npu_topo"]
        lines.append("### NPU 拓扑 (npu-smi info -t topo)")
        aff = topo.get("npu_numa_affinity") or []
        for row in aff:
            lines.append(f"- NPU {row.get('npu_id')} → NUMA {row.get('numa_id')}, cpu_affinity: {row.get('cpu_affinity', '-')}")
        if not aff:
            lines.append("- (表未解析，见下方原始输出)")
        raw = topo.get("npu_topo_raw") or ""
        if raw:
            lines.append("")
            lines.append("```")
            lines.append(raw[:1500])
            if len(raw) > 1500:
                lines.append("... (截断)")
            lines.append("```")
        lines.append("")
    if "npu_smi_info" in data:
        info = data["npu_smi_info"]
        mapping = info.get("npu_pid_mapping") or []
        if mapping:
            lines.append("### NPU 与 PID 对应关系 (npu-smi info)")
            for m in mapping:
                lines.append(f"- NPU {m.get('npu_id')} → PID {m.get('pid')}")
            lines.append("")
        lines.append("### npu-smi info 原始输出")
        lines.append("```")
        lines.append((info.get("npu_smi_info_raw") or "")[:2000])
        if len(info.get("npu_smi_info_raw") or "") > 2000:
            lines.append("... (截断)")
        lines.append("```")
        lines.append("")
    if data.get("errors"):
        lines.append("### 采集失败")
        lines.extend(f"- {e}" for e in data["errors"])
    return "\n".join(lines)


def main():
    args = sys.argv[1:]
    if "--md" in args:
        args = [a for a in args if a != "--md"]
        fmt = "md"
    else:
        fmt = "json"

    if not args:
        print("用法: collect_bottleneck_info.py <tid> [tid ...] [--md]", file=sys.stderr)
        sys.exit(1)

    pairs = parse_tids(args)
    if not pairs:
        print("未提供有效 tid", file=sys.stderr)
        sys.exit(1)

    data = collect_all(pairs)
    if fmt == "md":
        print(to_md(data))
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()


NPU0       NPU1       NPU2       NPU3       NPU4       NPU5       NPU6       NPU7       CPU Affinity
NPU0       X          HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       144-167
NPU1       HCCS       X          HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       144-167
NPU2       HCCS       HCCS       X          HCCS       HCCS       HCCS       HCCS       HCCS       96-119
NPU3       HCCS       HCCS       HCCS       X          HCCS       HCCS       HCCS       HCCS       96-119
NPU4       HCCS       HCCS       HCCS       HCCS       X          HCCS       HCCS       HCCS       0-23
NPU5       HCCS       HCCS       HCCS       HCCS       HCCS       X          HCCS       HCCS       0-23
NPU6       HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       X          HCCS       48-71
NPU7       HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       HCCS       X          48-71

Legend:

  X    = Self
  SYS  = Path traversing PCIe and NUMA nodes. Nodes are connected through SMP, such as QPI, UPI.
  PHB  = Path traversing PCIe and the PCIe host bridge of a CPU.
  PIX  = Path traversing a single PCIe switch
  PXB  = Path traversing multipul PCIe switches
  HCCS = Connection traversing HCCS.
  NA   = Unknown relationship.

  +------------------------------------------------------------------------------------------------+
| npu-smi 24.1.rc3                 Version: 24.1.rc3                                             |
+---------------------------+---------------+----------------------------------------------------+
| NPU   Name                | Health        | Power(W)    Temp(C)           Hugepages-Usage(page)|
| Chip                      | Bus-Id        | AICore(%)   Memory-Usage(MB)  HBM-Usage(MB)        |
+===========================+===============+====================================================+
| 0     910B3               | OK            | 96.3        50                0    / 0             |
| 0                         | 0000:C1:00.0  | 0           0    / 0          63676/ 65536         |
+===========================+===============+====================================================+
| 1     910B3               | OK            | 93.6        55                0    / 0             |
| 0                         | 0000:C2:00.0  | 0           0    / 0          63676/ 65536         |
+===========================+===============+====================================================+
| 2     910B3               | OK            | 91.6        52                0    / 0             |
| 0                         | 0000:81:00.0  | 0           0    / 0          63794/ 65536         |
+===========================+===============+====================================================+
| 3     910B3               | OK            | 95.2        51                0    / 0             |
| 0                         | 0000:82:00.0  | 0           0    / 0          63794/ 65536         |
+===========================+===============+====================================================+
| 4     910B3               | OK            | 337.2       73                0    / 0             |
| 0                         | 0000:01:00.0  | 66          0    / 0          59898/ 65536         |
+===========================+===============+====================================================+
| 5     910B3               | OK            | 290.9       69                0    / 0             |
| 0                         | 0000:02:00.0  | 9           0    / 0          59895/ 65536         |
+===========================+===============+====================================================+
| 6     910B3               | OK            | 99.6        57                0    / 0             |
| 0                         | 0000:41:00.0  | 0           0    / 0          3375 / 65536         |
+===========================+===============+====================================================+
| 7     910B3               | OK            | 94.9        55                0    / 0             |
| 0                         | 0000:42:00.0  | 0           0    / 0          3374 / 65536         |
+===========================+===============+====================================================+
+---------------------------+---------------+----------------------------------------------------+
| NPU     Chip              | Process id    | Process name             | Process memory(MB)      |
+===========================+===============+====================================================+
| 0       0                 | 193855        | python3                  | 60345                   |
+===========================+===============+====================================================+
| 1       0                 | 193856        | python3                  | 60345                   |
+===========================+===============+====================================================+
| 2       0                 | 193857        | python3                  | 60473                   |
+===========================+===============+====================================================+
| 3       0                 | 193858        | python3                  | 60473                   |
+===========================+===============+====================================================+
| 4       0                 | 2514877       | python                   | 56562                   |
+===========================+===============+====================================================+
| 5       0                 | 2514878       | python                   | 56562                   |
+===========================+===============+====================================================+
| No running processes found in NPU 6                                                            |
+===========================+===============+====================================================+
| No running processes found in NPU 7                                                            |
+===========================+===============+====================================================+