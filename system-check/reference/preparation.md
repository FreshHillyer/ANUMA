# 准备工作与环境要求

本文档对应完整排查流程的「准备工作」：系统检查、依赖安装、工具确认。进行 60 秒概览或任一维度深入排查前，建议先确认环境与工具可用。

## 环境要求

| 组件 | 版本要求 | 说明 |
|------|----------|------|
| 操作系统 | CentOS 7+ / Ubuntu 20.04+ / openEuler 22.04+ | 内核版本建议 4.9+，perf 和 BPF 支持更完善 |
| sysstat | 11.0+ | 提供 mpstat、iostat、pidstat、sar 等工具 |
| perf | 与内核版本匹配 | linux-tools-$(uname -r) |
| bcc-tools | 0.12+ | 基于 eBPF 的高级追踪工具集，需要内核 4.9+ |
| dstat | 0.7+ | 替代 vmstat/iostat 的综合监控工具（部分发行版已用 dool 替代） |

## 2.1 准备工作

### 2.1.1 系统检查

```bash
# 检查系统版本
cat /etc/os-release

# 检查内核版本（perf 和 bcc-tools 对内核版本有要求）
uname -r

# 检查资源状况
free -h
df -h
nproc
```

### 2.1.2 安装依赖（CentOS 7/8）

```bash
# CentOS 7
yum install -y sysstat perf iotop dstat strace lsof net-tools

# CentOS 8 / Rocky Linux 8
dnf install -y sysstat perf iotop dstat strace lsof

# 安装 bcc-tools（CentOS 8）
dnf install -y bcc-tools bcc-tools-doc

# 启动 sysstat 数据采集（默认每 10 分钟采集一次）
systemctl enable --now sysstat
```

### 2.1.3 安装依赖（Ubuntu 20.04/22.04）

```bash
apt update
apt install -y sysstat linux-tools-$(uname -r) iotop dstat strace lsof

# 安装 bcc-tools
apt install -y bpfcc-tools linux-headers-$(uname -r)

# 启用 sysstat 数据采集
sed -i 's/ENABLED="false"/ENABLED="true"/' /etc/default/sysstat
systemctl enable --now sysstat
```

### 2.1.4 安装依赖（openEuler 22.04+）

```bash
# openEuler 22.04+（dnf）
dnf install -y sysstat perf iotop dstat strace lsof

# 安装 bcc-tools（若仓库提供）
dnf install -y bcc-tools bcc-tools-doc 2>/dev/null || echo "bcc-tools 可选，需确认当前内核与仓库支持"

# 启动 sysstat 数据采集
systemctl enable --now sysstat
```

### 2.1.5 确认工具可用

```bash
# 逐个确认
mpstat -V
iostat -V
pidstat -V
perf --version
```

**注意**：perf 版本必须和内核版本匹配。如果 `perf --version` 报错，检查是否安装了对应内核版本的 linux-tools 包。Ubuntu 上经常因为内核升级后没装新的 linux-tools 导致 perf 不可用。
