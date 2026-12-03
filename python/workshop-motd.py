#!/usr/bin/env python3
# WORKSHOP_MOTD_MANAGED_PYTHON_V4
# Interactive Workshop MOTD -- one Python runtime and one small SSH profile hook.
# SPDX-License-Identifier: Apache-2.0
# Derived presentation: EXT IT GmbH MOTD, copyright (c) 2026 EXT IT GmbH.
# Upstream: https://github.com/EXT-IT/motd
# V3 compatibility reference: Julesc013/motd workshop-v3.0.0-rc.2.
# Python rewrite 2026-12-02. Full Apache licence follows the entry point.
"""A Linux SSH greeting: collect once, keep only leaders, render once.

Read in this order: company defaults, Context/observations, system collectors,
process collector, presentation/session collectors, management, CLI. Each
collector fills Context.data; the renderer has no command-execution side effects.
Runtime requirements: Python 3.8+ standard library, Linux procfs/sysfs. Optional
providers (ip, who, loginctl, systemctl, last) degrade explicitly when unavailable.
No samples, sleeps, network requests, daemon, privilege escalation or packages.

Change the literal DEFAULTS block for company policy. --set overrides a setting
for one invocation; --dump-settings shows the effective values. The installer
preserves installed editable defaults while checking integrity of managed code.
"""

import os
import sys
import time

VERSION = "4.0.0"
MIN_PYTHON = (3, 8)

# BEGIN COMPANY DEFAULTS
DEFAULTS = {
    "COMPANY_NAME": "Interactive",
    "MOTD_SUBTITLE": " | Workshop",
    "MARGIN": 2,
    "MAX_WIDTH": 100,
    "COLOR": "auto",                 # auto, always, never; no background colour
    "ACCENT_COLOR": "cyan",          # named ANSI colour; independent of status
    "COLOR_CODED": True,              # False uses the accent for all status colours
    "UNICODE": "auto",               # frame only; observations remain cell-safe
    "TOP_COUNT": 3,                   # 1..100; sessions are always uncapped
    "SHOW_KERNEL": True,
    "SHOW_HARDWARE": True,
    "SHOW_NETWORK": True,
    "SHOW_MEMORY": True,
    "SHOW_SWAP": True,
    "SHOW_STORAGE": True,
    "SHOW_SERVICES": True,
    "SHOW_UPDATES": True,
    "SHOW_SESSIONS": True,
    "SHOW_RECENT_LOGINS": True,
    "SHOW_TOP_CPU": True,
    "SHOW_TOP_RAM": True,
    "SHOW_TOP_IO": True,
    "SHOW_PROCESS_DIAGNOSTICS": False,  # routine coverage/CPU notes; --profile keeps them
    "SHOW_PROCESS_HINTS": False,      # opt-in commands for unavailable process panels
    "SHOW_SECURITY_DETAIL": False,    # optional fail2ban/Docker probes; --details
    "WARN_PERCENT": 70,
    "CRIT_PERCENT": 90,
    "TOTAL_BUDGET_MS": 2000,          # 0 disables cooperative collection deadline
    "PROCESS_BUDGET_MS": 0,           # 0 inherits the overall remaining allowance
    "PROBE_TIMEOUT_MS": 2000,         # each optional command, also capped by total
    "RECENT_COUNT": 3,                # independent of process leaders
    "DOCKER_SOCKET": "/var/run/docker.sock",  # local Unix socket; --details only
    "MOTD_FOOTER": "",
    # label|unit; alternative units share a label and are displayed once.
    "SERVICE_CANDIDATES": [
        "SSH|ssh.service", "SSH|sshd.service", "FTP|vsftpd.service",
        "TFTP|tftpd-hpa.service", "TFTP|tftp.service", "RDP|xrdp.service",
        "SMART|smartmontools.service", "SMART|smartd.service", "Samba|smbd.service",
        "NFS|nfs-server.service", "NFS|nfs-kernel-server.service",
        "DNS/PXE|dnsmasq.service", "DHCP|isc-dhcp-server.service",
        "DHCP|kea-dhcp4-server.service", "DNS|bind9.service", "DNS|named.service",
        "UFW|ufw.service", "Firewall|firewalld.service", "fail2ban|fail2ban.service",
        "Docker|docker.service", "Containerd|containerd.service", "Podman|podman.socket",
        "PostgreSQL|postgresql.service", "MariaDB|mariadb.service", "MySQL|mysql.service",
        "Redis|redis-server.service", "MongoDB|mongod.service", "InfluxDB|influxdb.service",
        "Nginx|nginx.service", "Apache|apache2.service", "Apache|httpd.service",
        "Caddy|caddy.service", "Traefik|traefik.service", "HAProxy|haproxy.service",
        "CrowdSec|crowdsec.service", "ClamAV|clamav-daemon.service",
        "Sophos|sophos-spl.service", "Sophos|sav-protect.service", "Wazuh|wazuh-agent.service",
        "Wazuh|wazuh-manager.service", "auditd|auditd.service", "Salt|salt-minion.service",
        "NetBird|netbird.service", "Prometheus|prometheus.service", "Grafana|grafana-server.service",
        "Zabbix|zabbix-agent2.service", "Zabbix|zabbix-agent.service", "SNMP|snmpd.service",
        "Keepalived|keepalived.service", "Postfix|postfix.service", "Dovecot|dovecot.service",
        "SSSD|sssd.service", "Veeam|veeamservice.service", "NinjaOne|ninjarmm-agent.service",
        "Proxmox|pve-cluster.service",
    ],
    "REQUIRED_SERVICES": [],          # e.g. ["SSH|ssh.service"]; missing is explicit
}
# END COMPANY DEFAULTS


# ---- Collection context and bounded observations ---------------------------
class Context:
    """One invocation's state. Missing observations never become healthy zeros."""

    def __init__(self, cfg=None, fixture="", columns=None, env=None):
        self.cfg = dict(DEFAULTS if cfg is None else cfg)
        self.fixture = os.path.abspath(fixture) if fixture else ""
        self.proc = self.fixture + "/proc" if fixture else "/proc"
        self.passwd = self.fixture + "/passwd" if fixture else "/etc/passwd"
        self.source = os.path.abspath(__file__)
        self.columns = columns
        self.env = dict(os.environ if env is None else env)
        self.uid = os.getuid()
        self.started = time.monotonic()
        timeout = self.cfg["TOTAL_BUDGET_MS"]
        self.deadline = self.started + timeout / 1000.0 if timeout else float("inf")
        self.exhausted = False
        self.diagnostics = []
        self.profiles = []
        self._commands = {}
        self.data = {
            "HOST": "unknown", "OS": "unknown", "KERNEL": "unknown", "ARCH": "unknown",
            "USER": str(self.uid), "TYPE": "unknown", "CPU_MODEL": "unknown", "CORES": 0,
            "UPTIME": "unknown", "LOAD": "unknown", "IPS": "unavailable or no relevant address",
            "MEM_TOTAL": -1, "MEM_AVAILABLE": -1, "SWAP_TOTAL": -1, "SWAP_FREE": -1,
            "TOP_CPU": [], "TOP_RAM": [], "TOP_IO": [], "DISKS": [], "DRIVES": [],
            "SESSION_ROWS": [], "SERVICE_ROWS": [], "HISTORY": [], "SECURITY": [],
            "PROCESS_NOTE": "process collection unavailable", "SESSIONS_NOTE": "session sources unavailable",
            "SERVICES_NOTE": "not queried", "UPDATES": "unknown (no readable local cache)",
            "WHO_OK": False, "LOGIND_OK": False, "REBOOT": False,
            "PROC_PARTIAL": 0, "IO_DENIED": 0, "IO_INVALID": 0,
        }

    def warn(self, message):
        self.diagnostics.append(clean(message, 512))

    def budget_left(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self.exhausted = True
            return 0.0
        return remaining

    def read(self, path, limit=1048576):
        try:
            with open(path, "rb") as stream:
                content = stream.read(limit + 1)
            if len(content) > limit:
                self.warn("truncated local observation: " + str(path))
                content = content[:limit]
            return content.decode("utf-8", "replace").rstrip("\n")
        except OSError:
            return ""

    def command(self, name):
        # Fixed system directories; an SSH client's PATH never supplies a probe.
        if name not in self._commands:
            self._commands[name] = None
            if "/" not in name:
                for directory in ("/usr/sbin", "/usr/bin", "/sbin", "/bin"):
                    path = directory + "/" + name
                    if os.path.isfile(path) and os.access(path, os.X_OK):
                        self._commands[name] = path
                        break
        return self._commands[name]

    def observe(self, name, argv, timeout_ms=None):
        if self.fixture:
            path = self.fixture + "/" + name
            return (self.read(path), 0) if os.path.isfile(path) else ("", 1)
        remaining = self.budget_left()
        if not remaining:
            self.warn(name + ": skipped (collection allowance exhausted)")
            return "", 124
        executable = self.command(argv[0])
        if not executable:
            self.warn(argv[0] + ": command not installed")
            return "", 127
        # Import subprocess only when a live optional provider needs it. Fixtures
        # and direct process-only inspection avoid this startup work entirely.
        import subprocess
        allowance = min(remaining, (timeout_ms or self.cfg["PROBE_TIMEOUT_MS"]) / 1000.0)
        environment = dict(self.env, PATH="/usr/sbin:/usr/bin:/sbin:/bin", LC_ALL="C", LANG="C")
        if name == "docker":
            # A workshop summary must not contact a remote Docker context.
            # The argv supplies an explicit local Unix socket; remove conflicting
            # client environment settings while retaining ordinary HOME/config.
            for key in ("DOCKER_CONTEXT", "DOCKER_HOST", "DOCKER_TLS", "DOCKER_TLS_VERIFY"):
                environment.pop(key, None)
        process = None
        try:
            process = subprocess.Popen([executable] + list(argv[1:]), stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       env=environment, start_new_session=True)
            output, _ = process.communicate(timeout=allowance)
            code = process.returncode
        except subprocess.TimeoutExpired:
            # Kill the probe's process group, including children holding its pipe.
            import signal
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            output, _ = process.communicate()
            self.warn("%s: timed out (%.0f ms allowance)" % (name, allowance * 1000))
            return "", 124
        except OSError as error:
            self.warn("%s: unavailable (%s)" % (name, error.strerror))
            return "", 127
        if len(output) > 4 * 1024 * 1024:
            self.warn(name + ": output exceeds 4 MiB; observation rejected")
            return "", 1
        if code:
            self.warn("%s: exit %d" % (name, code))
        return output.decode("utf-8", "replace").rstrip("\n"), code

    def stage(self, name, function):
        before = time.monotonic()
        result = function(self)
        self.profiles.append((name, int((time.monotonic() - before) * 1000000)))
        return result


# ---- Direct system facts and small optional providers -----------------------
def collect_system(ctx):
    data, cfg = ctx.data, ctx.cfg
    for key, path in (("HOST", "sys/kernel/hostname"), ("KERNEL", "sys/kernel/osrelease")):
        data[key] = ctx.read(ctx.proc + "/" + path, 4096) or "unknown"
    uname = os.uname()
    data["ARCH"] = uname.machine
    osfile = ctx.fixture + "/os-release" if ctx.fixture else "/etc/os-release"
    for line in ctx.read(osfile, 65536).splitlines():
        if line.startswith("PRETTY_NAME="):
            data["OS"] = line.partition("=")[2].strip('"')
            break
    for line in ctx.read(ctx.passwd).splitlines():
        fields = line.split(":", 3)
        if len(fields) == 4 and fields[2] == str(ctx.uid):
            data["USER"] = fields[0]
            break
    if ctx.fixture:
        data["USER"] = ctx.read(ctx.fixture + "/user", 4096) or data["USER"]
        data["ARCH"] = ctx.read(ctx.fixture + "/arch", 4096) or data["ARCH"]
    if cfg["SHOW_HARDWARE"]:
        # Read only the short CPU prefix of proc/stat, then stop at the first
        # model in cpuinfo. Hundreds of CPUs do not require parsing cpuinfo in full.
        cores = 0
        try:
            with open(ctx.proc + "/stat", "rb") as stream:
                for line in stream:
                    name = line.split(b" ", 1)[0]
                    if name == b"cpu":
                        continue
                    if name.startswith(b"cpu") and name[3:].isdigit():
                        cores += 1
                    else:
                        break
        except OSError:
            pass
        model = ""
        fallback_cores = 0
        try:
            with open(ctx.proc + "/cpuinfo", encoding="utf-8", errors="replace") as stream:
                for line in stream:
                    key, _, value = line.partition(":")
                    key = key.strip()
                    if key == "processor":
                        fallback_cores += 1
                    if key in ("model name", "Hardware", "Processor") and not model:
                        model = value.strip()
                    if cores and model:
                        break
        except OSError:
            pass
        data["CORES"] = cores or fallback_cores
        data["CPU_MODEL"] = model or "unknown"
    uptime = ctx.read(ctx.proc + "/uptime", 128).split()
    if uptime:
        try:
            seconds = int(uptime[0].split(".", 1)[0])
            if seconds >= 0:
                data["UPTIME"] = "%dd %02dh %02dm" % (seconds // 86400, seconds % 86400 // 3600, seconds % 3600 // 60)
        except ValueError:
            pass
    load = ctx.read(ctx.proc + "/loadavg", 256).split()
    if len(load) >= 3:
        data["LOAD"] = ", ".join(load[:3])
    memory_keys = {"MemTotal": "MEM_TOTAL", "MemAvailable": "MEM_AVAILABLE",
                   "SwapTotal": "SWAP_TOTAL", "SwapFree": "SWAP_FREE"}
    if cfg["SHOW_MEMORY"] or cfg["SHOW_SWAP"]:
        for line in ctx.read(ctx.proc + "/meminfo", 65536).splitlines():
            fields = line.split()
            key = memory_keys.get(fields[0].rstrip(":")) if fields else None
            if key and len(fields) >= 2 and fields[1].isascii() and fields[1].isdigit() and len(fields[1]) < 20:
                data[key] = int(fields[1])
    if ctx.fixture:
        virt, code = ctx.observe("virt", ["systemd-detect-virt"])
    else:
        virt = ctx.read("/run/systemd/container", 256)
        if not virt:
            virt, code = ctx.observe("virt", ["systemd-detect-virt"])
        else:
            code = 0
    if code == 0 or virt == "none":
        data["TYPE"] = {"none": "Bare metal", "kvm": "KVM virtual machine", "qemu": "KVM virtual machine"}.get(virt, virt or "unknown")
    for key in ("HOST", "OS", "KERNEL", "USER", "CPU_MODEL", "TYPE", "LOAD", "ARCH"):
        data[key] = clean(data[key], 256)


def collect_network(ctx):
    output, code = ctx.observe("ip", ["ip", "-o", "addr", "show"])
    addresses, seen = [], set()
    if code == 0:
        for line in output.splitlines():
            fields = line.split()
            if len(fields) < 4:
                continue
            interface, family, address = fields[1:4]
            if family not in ("inet", "inet6") or interface == "lo" or interface.startswith(
                    ("docker", "br-", "veth", "cni", "kube", "flannel", "calico", "weave")):
                continue
            address = address.split("/", 1)[0]
            if address.startswith("fe80:") or address in seen:
                continue
            seen.add(address)
            addresses.append(clean(interface + " " + address, 100))
    ctx.data["IPS"] = "; ".join(addresses) or "unavailable or no relevant address"


def collect_disks(ctx):
    data = ctx.data
    data["DISKS"], data["DRIVES"] = [], []
    if ctx.fixture:
        output, code = ctx.observe("df", ["df", "-PTk", "/"])
        if not code:
            for line in output.splitlines():
                fields = line.split()
                if len(fields) == 7 and fields[-1] == "/" and all(
                        field.isascii() and field.isdigit() and len(field) <= 15 for field in fields[2:5]):
                    total, used, available = map(int, fields[2:5])
                    if total > 0:
                        data["DISKS"].append(("/", used, total, available))
                        break
    elif ctx.budget_left():
        try:
            stat = os.statvfs("/")
            size = stat.f_frsize
            if stat.f_blocks > 0:
                data["DISKS"].append(("/", (stat.f_blocks - stat.f_bfree) * size // 1024,
                                      stat.f_blocks * size // 1024, stat.f_bavail * size // 1024))
        except OSError as error:
            ctx.warn("root filesystem unavailable: " + str(error))
    directory = ctx.fixture + "/sys/class/block" if ctx.fixture else "/sys/class/block"
    try:
        with os.scandir(directory) as entries:
            names = sorted(entry.name for entry in entries)
    except OSError:
        return
    for name in names:
        if not ctx.budget_left():
            ctx.warn("whole disk inventory partial (collection allowance exhausted)")
            break
        if name.startswith(("loop", "ram", "zram", "dm-", "md", "sr")) or (
                name.startswith("mmcblk") and ("boot" in name or name.endswith("rpmb"))):
            continue
        if not name or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.!+-" for c in name):
            continue
        path = directory + "/" + name
        if os.path.exists(path + "/partition") or not os.path.isdir(path + "/device"):
            continue
        if ctx.read(path + "/hidden", 16).strip() == "1":
            continue
        sectors = ctx.read(path + "/size", 64).strip()
        if sectors.isascii() and sectors.isdigit() and len(sectors) <= 16 and 0 < int(sectors) <= 18014398509481983:
            data["DRIVES"].append("/dev/%s %s" % (name.replace("!", "/"), human(int(sectors) * 512)))


def collect_services(ctx):
    """One systemctl query for all discovered units; no per-service processes."""
    labels, units, required = {}, [], set()
    for item in ctx.cfg["SERVICE_CANDIDATES"] + ctx.cfg["REQUIRED_SERVICES"]:
        label, unit = item.split("|", 1)
        labels[unit] = label
        if ctx.fixture or any(os.path.exists(directory + "/" + unit) for directory in
                              ("/etc/systemd/system", "/run/systemd/system", "/usr/lib/systemd/system", "/lib/systemd/system")):
            if unit not in units:
                units.append(unit)
    for item in ctx.cfg["REQUIRED_SERVICES"]:
        unit = item.split("|", 1)[1]
        required.add(unit)
        if unit not in units:
            units.append(unit)
    if not units:
        ctx.data["SERVICES_NOTE"] = "no recognised installed units"
        return
    output, code = ctx.observe("services", ["systemctl", "show", "--no-pager", "-p", "Id", "-p", "Names",
                                            "-p", "LoadState", "-p", "ActiveState", "--"] + units)
    note = ""
    if code > 1 or not output:
        output, note = "", "service state unavailable"
    states, loads, record = {}, {}, {}
    for line in (output + "\n\n").splitlines():
        if "=" in line:
            key, _, value = line.partition("=")
            record[key] = value
        elif not line:
            if record.get("Id"):
                for name in [record["Id"]] + record.get("Names", "").split():
                    states[name] = record.get("ActiveState", "unknown")
                    loads[name] = record.get("LoadState", "unknown")
            record = {}
    rows, seen, unknown = [], set(), 0
    for unit in units:
        label, state, load = labels[unit], states.get(unit, "unknown"), loads.get(unit, "unknown")
        if load not in ("stub", "loaded", "not-found", "bad-setting", "error", "merged", "masked"):
            load = "unknown"
        if state not in ("active", "reloading", "inactive", "failed", "activating", "deactivating", "maintenance", "refreshing") or load == "unknown":
            state = "unknown"
        if load == "not-found" and unit not in required:
            continue
        if load in ("not-found", "masked", "bad-setting", "error"):
            state = "missing" if load == "not-found" else load
        if state == "unknown" and unit not in required:
            unknown += 1
            continue
        if label not in seen:
            seen.add(label)
            rows.append((clean(label, 24), state))
    if unknown:
        note += ("; " if note else "") + "%d optional unit states unavailable" % unknown
    ctx.data["SERVICE_ROWS"], ctx.data["SERVICES_NOTE"] = rows, note

# ── Process leaders: one procfs pass, no sampling delay or helper commands. ──
# Linux has no unprivileged "highest process" index. Every visible candidate
# must be inspected, even for --top 1. Only the K winners are retained; K=1
# uses a single comparison and assignment. CPU and I/O are lifetime averages,
# preserving V3 semantics. RSS is the kernel's inexpensive, approximate count.

def _proc_read_at(directory, name, limit=4096):
    """Read a small proc entry relative to a pinned process directory."""
    fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW,
                 dir_fd=directory)
    try:
        raw = os.read(fd, limit + 1)
        if len(raw) > limit:
            raise ValueError("oversized proc entry")
        return raw
    finally:
        os.close(fd)


def _proc_uint(raw):
    """Accept kernel unsigned counters, rejecting signs and corrupt fixtures."""
    if not raw or len(raw) > 20 or not raw.isdigit():
        raise ValueError("invalid unsigned proc value")
    value = int(raw)
    if value > 18446744073709551615:
        raise ValueError("proc counter exceeds uint64")
    return value


def _proc_stat(raw, pid):
    # comm may itself contain spaces, newlines and ')' characters. The last
    # ') ' is the delimiter; splitting the entire line would shift fields.
    prefix = str(pid).encode("ascii") + b" ("
    end = raw.rfind(b") ")
    if not raw.startswith(prefix) or end < len(prefix):
        raise ValueError("invalid process identity")
    fields = raw[end + 2:].split()
    if len(fields) < 22:
        raise ValueError("short process stat")
    user = _proc_uint(fields[11])
    system = _proc_uint(fields[12])
    start = _proc_uint(fields[19])
    rss = _proc_uint(fields[21])
    return start, user + system, rss, raw[len(prefix):end]


def _proc_io(raw):
    read_bytes = write_bytes = None
    for line in raw.splitlines():
        if line.startswith(b"read_bytes:"):
            if read_bytes is not None:
                raise ValueError("duplicate read_bytes")
            read_bytes = _proc_uint(line[11:].strip())
        elif line.startswith(b"write_bytes:"):
            if write_bytes is not None:
                raise ValueError("duplicate write_bytes")
            write_bytes = _proc_uint(line[12:].strip())
    if read_bytes is None or write_bytes is None:
        raise ValueError("missing I/O counters")
    return read_bytes, write_bytes


def _proc_offer(best, item, count):
    """Descending score, ascending PID; no full population sort or storage."""
    # Callers check the cutoff first. Tie ordering is deterministic even when
    # directory enumeration order differs. For small K, insertion is cheap
    # and clearer than a heap plus reverse ordering and an extra import.
    if count == 1:
        best[:] = [item]
        return
    index = len(best)
    while index and item[:2] > best[index - 1][:2]:
        index -= 1
    best.insert(index, item)
    if len(best) > count:
        best.pop()


def _proc_uptime_ns(text):
    token = text.split()[0]
    whole, _, fraction = token.partition(".")
    if (not whole.isdigit() or len(whole) > 12 or len(fraction) > 9 or
            (fraction and not fraction.isdigit())):
        raise ValueError("invalid uptime")
    return int(whole) * 1000000000 + int((fraction + "000000000")[:9])


def _proc_owner(ctx, pid, start):
    """Resolve a winner's effective UID without a directory-service/NSS call."""
    directory = -1
    try:
        directory = os.open(os.path.join(ctx.proc, str(pid)),
                            os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC |
                            os.O_NOFOLLOW)
        if _proc_stat(_proc_read_at(directory, "stat"), pid)[0] != start:
            return None
        for line in _proc_read_at(directory, "status", 65536).splitlines():
            if line.startswith(b"Uid:"):
                fields = line.split()
                return _proc_uint(fields[2]) if len(fields) >= 3 else None
    except (OSError, ValueError):
        return None
    finally:
        if directory >= 0:
            os.close(directory)
    return None


def collect_processes(ctx):
    """Collect current RSS and no-wait lifetime CPU/storage-I/O leaders.

    /proc observations are sequential, not a transaction. The opened PID
    directory prevents subsequent reads from accidentally addressing a reused
    PID. A later owner lookup checks starttime again. Unknown ownership is '?',
    never guessed from proc-directory ownership (which dumpability can change).
    """
    cfg, data = ctx.cfg, ctx.data
    cpu_on, ram_on, io_on = (cfg.get(key, True) for key in
                            ("SHOW_TOP_CPU", "SHOW_TOP_RAM", "SHOW_TOP_IO"))
    data.update(TOP_CPU=[], TOP_RAM=[], TOP_IO=[], PROC_PARTIAL=0,
                IO_DENIED=0, IO_INVALID=0, PROCESS_NOTE="Process snapshot unavailable")
    stats = dict(seen=0, enumerated=0, io_readable=0, io_denied=0,
                 io_invalid=0, raced=0, stat_unreadable=0, stat_invalid=0,
                 owner_unknown=0, partial=0, timed_out=0)
    data["PROCESS_STATS"] = stats
    if not (cpu_on or ram_on or io_on):
        data["PROCESS_NOTE"] = "disabled"
        return
    count = cfg.get("TOP_COUNT", 3)
    cpu_best, ram_best, io_best = [], [], []
    deadline = ctx.deadline if ctx.deadline > 0 else float("inf")
    process_ms = cfg.get("PROCESS_BUDGET_MS", 0)
    if process_ms:
        deadline = min(deadline, time.monotonic() + process_ms / 1000.0)
    try:
        hz = 100 if ctx.fixture else os.sysconf("SC_CLK_TCK")
        page_size = 4096 if ctx.fixture else os.sysconf("SC_PAGE_SIZE")
        if hz <= 0 or page_size <= 0:
            raise ValueError("invalid kernel clock/page size")
        if ctx.fixture:
            fixed_up = _proc_uptime_ns(ctx.read(os.path.join(ctx.proc, "uptime")))
            now_boot = lambda: fixed_up
        elif hasattr(time, "CLOCK_BOOTTIME"):
            now_boot = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        else:
            # Compatibility fallback. Reading uptime once plus monotonic elapsed
            # avoids a procfs open per PID on kernels lacking CLOCK_BOOTTIME.
            fixed_up = _proc_uptime_ns(ctx.read(os.path.join(ctx.proc, "uptime")))
            fixed_mono = time.monotonic_ns()
            now_boot = lambda: fixed_up + time.monotonic_ns() - fixed_mono
        entries = os.scandir(ctx.proc)
    except (OSError, ValueError, IndexError):
        ctx.warn("processes: procfs or kernel clock unavailable")
        return
    self_pid = os.getpid()
    proc_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW
    scan_start = time.monotonic_ns()
    with entries:
        for entry in entries:
            name = entry.name
            if not name.isascii() or not name.isdigit():
                continue
            pid = int(name)
            if not ctx.fixture and pid == self_pid:
                continue
            stats["enumerated"] += 1
            if time.monotonic() >= deadline:
                stats["partial"] = stats["timed_out"] = 1
                ctx.exhausted = time.monotonic() >= ctx.deadline > 0
                break
            directory = -1
            try:
                directory = os.open(entry.path, proc_flags)
                start, cpu_ticks, rss_pages, comm = _proc_stat(
                    _proc_read_at(directory, "stat"), pid)
                stats["seen"] += 1
                age_ns = now_boot() - start * 1000000000 // hz
                # The kernel start time has tick resolution. Do not invent an
                # age of one second for a process born during this observation.
                if cpu_on and age_ns > 0:
                    cpu10 = cpu_ticks * 1000000000000 // (hz * age_ns)
                    item = (cpu10, -pid, start, comm)
                    if len(cpu_best) < count or item[:2] > cpu_best[-1][:2]:
                        _proc_offer(cpu_best, item, count)
                if ram_on:
                    item = (rss_pages * page_size // 1024, -pid, start, comm)
                    if len(ram_best) < count or item[:2] > ram_best[-1][:2]:
                        _proc_offer(ram_best, item, count)
                if not io_on:
                    continue
                try:
                    read_bytes, write_bytes = _proc_io(_proc_read_at(directory, "io"))
                    # Read the clock adjacent to I/O; young processes late in a
                    # long scan must not use the scan's earlier denominator.
                    age_ns = now_boot() - start * 1000000000 // hz
                    if age_ns <= 0:
                        raise ValueError("process age below clock resolution")
                    read_rate = read_bytes * 1000000000 // age_ns
                    write_rate = write_bytes * 1000000000 // age_ns
                    item = (read_rate + write_rate, -pid, start, comm,
                            read_rate, write_rate)
                    stats["io_readable"] += 1
                    if len(io_best) < count or item[:2] > io_best[-1][:2]:
                        _proc_offer(io_best, item, count)
                except OSError as exc:
                    key = "io_denied" if exc.errno in (1, 13) else "raced"
                    stats[key] += 1
                except ValueError:
                    stats["io_invalid"] += 1
            except OSError as exc:
                key = "stat_unreadable" if exc.errno in (1, 13) else "raced"
                stats[key] += 1
            except ValueError:
                stats["stat_invalid"] += 1
            finally:
                if directory >= 0:
                    os.close(directory)
    stats["scan_us"] = (time.monotonic_ns() - scan_start) // 1000

    # Defer name sanitizing, passwd parsing and UID reads until after ranking.
    # At most 3*K process identities survive. No network-backed pwd.getpwuid().
    names = {}
    for line in ctx.read(ctx.passwd).splitlines():
        fields = line.split(":")
        if (len(fields) >= 3 and fields[0] and fields[2].isascii() and
                fields[2].isdigit() and len(fields[2]) <= 10):
            uid = int(fields[2])
            if uid <= 4294967295:
                names.setdefault(uid, clean(fields[0], 32))
    owners = {}
    owner_start = time.monotonic_ns()
    for rows in (cpu_best, ram_best, io_best):
        for item in rows:
            identity = (-item[1], item[2])
            if identity not in owners:
                now = time.monotonic()
                if now >= deadline:
                    uid = None
                    stats["partial"] = stats["timed_out"] = 1
                    ctx.exhausted = now >= ctx.deadline > 0
                else:
                    uid = _proc_owner(ctx, *identity)
                owners[identity] = names.get(uid, str(uid)) if uid is not None else "?"
                if uid is None:
                    stats["owner_unknown"] += 1
    stats["owners_us"] = (time.monotonic_ns() - owner_start) // 1000
    for key, best in (("TOP_CPU", cpu_best), ("TOP_RAM", ram_best)):
        data[key] = [(str(-item[1]), owners[(-item[1], item[2])], item[0],
                      clean(item[3].decode("utf-8", "replace"), 64)) for item in best]
    data["TOP_IO"] = [(str(-item[1]), owners[(-item[1], item[2])], item[4], item[5],
                       item[0], clean(item[3].decode("utf-8", "replace"), 64))
                      for item in io_best]
    note = "CPU/I/O: lifetime avg; I/O coverage %d/%d" % (stats["io_readable"], stats["seen"])
    if not io_on:
        note = "CPU: lifetime avg; RAM: current RSS"
    if stats["timed_out"]:
        note += "; time budget reached"
    if stats["stat_unreadable"]:
        stats["partial"] = 1
        note += "; %d unreadable process records" % stats["stat_unreadable"]
    if stats["stat_invalid"]:
        stats["partial"] = 1
        note += "; %d invalid process records" % stats["stat_invalid"]
    if stats["io_denied"]:
        note += "; %d unreadable" % stats["io_denied"]
    if stats["io_invalid"]:
        note += "; %d unavailable" % stats["io_invalid"]
    data.update(PROCESS_NOTE=note, PROC_PARTIAL=stats["partial"],
                IO_DENIED=stats["io_denied"], IO_INVALID=stats["io_invalid"],
                PROC_COUNT=stats["seen"], IO_READABLE=stats["io_readable"],
                IO_RACED=stats["raced"])
    for key in ("stat_unreadable", "stat_invalid", "raced", "owner_unknown"):
        if stats[key]:
            ctx.warn("processes: %s=%d" % (key, stats[key]))


# ── Cell-safe values and one shared terminal geometry ─────────────────────────

def clean(value, limit=1024, keep_pipe=False):
    """Treat observations as plain data; never allow terminal control sequences."""
    text = str(value)
    text = ''.join(' ' if ord(c) < 32 or ord(c) == 127 else
                   '?' if ord(c) > 126 else c for c in text)
    if not keep_pipe:
        text = text.replace('|', '/')
    return text[:limit]


def fit(value, width, right=False):
    """Clip ASCII data by terminal cells, with the same ellipsis as V3."""
    if width < 1:
        return ''
    text = str(value)
    if len(text) > width:
        text = text[:width - 3] + '...' if width >= 4 else text[:width]
    return text.rjust(width) if right else text.ljust(width)


def human(value):
    """Integer IEC formatting: one fractional digit, truncated rather than rounded."""
    if not isinstance(value, int) or value < 0:
        return '?'
    units = ('B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB')
    unit = 0
    while value >= 1048576 and unit < 5:
        value //= 1024
        unit += 1
    if value >= 1024 and unit < 5:
        return '%d.%d %s' % (value // 1024, value % 1024 * 10 // 1024, units[unit + 1])
    return '%d %s' % (value, units[unit])


def number(value, scale):
    """V3's compact nonnegative metric format, retaining integer precision."""
    if not isinstance(value, int) or value < 0:
        return '?'
    whole, fraction = divmod(value, scale)
    if whole < 100000:
        return '%d.%d' % (whole, fraction * 10 // scale)
    if whole < 10000000:
        return str(whole)
    return ('%.1e' % whole).replace('e+0', 'e+')


def capabilities(ctx):
    """One ioctl replaces an stty subprocess; redirected output is uncoloured."""
    cfg, env = ctx.cfg, ctx.env
    columns = ctx.columns
    if columns is None:
        try:
            columns = os.get_terminal_size(1).columns
        except OSError:
            try:
                columns = int(env.get('COLUMNS', '80'))
            except ValueError:
                columns = 80
    if not 10 <= columns <= 500:
        columns = 80
    columns = min(columns, cfg['MAX_WIDTH'])
    margin = 1 if columns < 60 else cfg['MARGIN']
    ctx.width, ctx.margin = columns - margin * 2, ' ' * margin
    term = env.get('TERM', 'dumb')
    known_term = (term.startswith(('xterm', 'screen', 'tmux', 'rxvt', 'foot'))
                  or term in ('linux', 'ansi', 'alacritty', 'wezterm'))
    ctx.colour = cfg['COLOR'] == 'always' or (
        cfg['COLOR'] == 'auto' and os.isatty(1) and not env.get('NO_COLOR') and known_term)
    locale = env.get('LC_ALL') or env.get('LC_CTYPE') or env.get('LANG', 'C')
    utf8 = 'utf-8' in locale.lower() or 'utf8' in locale.lower()
    ctx.unicode = cfg['UNICODE'] == 'always' or (
        cfg['UNICODE'] == 'auto' and term != 'dumb' and utf8)


# ── Current sessions: merge independent providers conservatively ─────────────

def _session_stamp(stamp):
    """Comparable login minute; retain a year whenever the source supplies it."""
    import re
    months = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
              'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
    year = month = day = clock = ''
    fields = stamp.split()
    for index, token in enumerate(fields):
        if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', token):
            year, month, day = token.split('-')
        elif token in months and index + 1 < len(fields):
            month = '%02d' % (months.index(token) + 1)
            day = fields[index + 1]
        if re.fullmatch(r'[0-9]{2}:[0-9]{2}(:[0-9]{2})?', token):
            clock = token[:5]
    if not month or not day.isdigit() or len(day) > 2 or not clock:
        return ''
    return ('%s-' % year if year else '') + '%s-%02d %s' % (month, int(day), clock)


def _who_record(line):
    """Recognise traditional and systemd coreutils service/TTY/date layouts."""
    import re
    fields = line.split()
    date_at, count = -1, 0
    for index in range(2, len(fields)):
        tail = fields[index:]
        if (len(tail) >= 2 and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', tail[0])
                and re.fullmatch(r'[0-9]{2}:[0-9]{2}(:[0-9]{2})?', tail[1])):
            date_at, count = index, 2
            break
        if (len(tail) >= 3 and tail[0] in ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                                           'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
                and re.fullmatch(r'[0-9]{1,2}', tail[1])
                and re.fullmatch(r'[0-9]{2}:[0-9]{2}(:[0-9]{2})?', tail[2])):
            date_at, count = index, 3
            break
    if date_at < 2:
        return None
    name, tty = fields[0], fields[date_at - 1]
    if tty.startswith('/dev/'):
        tty = tty[5:]
    service = fields[1] if date_at > 2 else ''
    stamp = ' '.join(fields[date_at:date_at + count])
    host = ' '.join(fields[date_at + count:])
    if host.startswith('('):
        host = host[1:]
    if host.endswith(')'):
        host = host[:-1]
    host = host or 'local'
    if not (tty.startswith(('pts/', 'tty', 'seat', 'hvc')) or tty == 'console'
            or (tty.startswith(':') and len(tty) > 1 and tty[1].isdigit())):
        service, tty = service or tty, 'no-tty'
    return name, tty, stamp, host, service


def collect_sessions(ctx):
    """Report every visible session. The process leader limit never applies here."""
    data, rows, seen = ctx.data, [], set()
    who_services, who_stamps, matched = [], [], set()

    def add(name, tty, stamp, host, identity=None):
        if not name:
            return False
        name, tty = clean(name, 64), clean(tty, 32)
        stamp, host = clean(stamp, 64), clean(host, 256)
        key = identity if identity is not None else (name, tty)
        if key in seen:
            return False
        seen.add(key)
        rows.append((name, tty or '-', stamp or '-', host or '-'))
        return True

    who_text, who_rc = ctx.observe('who', ['who'])
    who_ok, invalid = who_rc == 0, 0
    if who_ok:
        for line in who_text.splitlines():
            if not line:
                continue
            parsed = _who_record(line)
            if parsed is None:
                invalid += 1
                continue
            name, tty, stamp, host, service = parsed
            identity = ('who', len(rows)) if tty == 'no-tty' else None
            if add(name, tty, stamp, host, identity):
                who_services.append(service)
                who_stamps.append(_session_stamp(stamp))
    who_count = len(rows)
    if ctx.fixture:
        logind_text, logind_rc = ctx.observe('loginctl', [])
    else:
        listed, logind_rc = ctx.observe('loginctl-list', ['loginctl', 'list-sessions', '--no-legend', '--no-pager'])
        ids = [line.split()[0] for line in listed.splitlines()
               if line.split() and line.split()[0].isascii() and line.split()[0].isalnum()]
        logind_text = ''
        if logind_rc == 0 and ids:
            argv = ['loginctl', 'show-session'] + ids + ['--no-pager']
            for prop in ('Id', 'Name', 'TTY', 'RemoteHost', 'Timestamp', 'Type',
                         'Class', 'State', 'Service', 'Display', 'Seat'):
                argv += ['-p', prop]
            logind_text, logind_rc = ctx.observe('loginctl', argv)
    logind_ok = logind_rc == 0

    def merge(record):
        name = record.get('Name', '')
        if (not name or record.get('Class', 'user') not in ('', 'user', 'user-early', 'user-light')
                or record.get('State') == 'closing'):
            return
        tty = record.get('TTY', '')
        if tty.startswith('/dev/'):
            tty = tty[5:]
        session_id = record.get('Id', '')
        env = ctx.env
        if (not ctx.fixture and env.get('SSH_TTY') and env.get('SSH_CONNECTION')
                and env.get('XDG_SESSION_ID') and session_id == env['XDG_SESSION_ID']):
            tty = env['SSH_TTY']
            tty = tty[5:] if tty.startswith('/dev/') else tty
        stamp, host = record.get('Timestamp', ''), record.get('RemoteHost') or 'local'
        stamp_key = _session_stamp(stamp)
        for index in range(who_count):
            if index in matched:
                continue
            old_name, old_tty, old_stamp, old_host = rows[index]
            if old_name != name:
                continue
            if tty and old_tty != 'no-tty':
                if tty != old_tty:
                    continue
            elif ((record.get('Display') and record['Display'] == old_host)
                  or (record.get('Seat') and record['Seat'] == old_tty)):
                pass
            else:
                old_key = who_stamps[index]
                if not stamp_key or not old_key:
                    continue
                if stamp_key != old_key:
                    if len(old_key) == 11:
                        if stamp_key[5:] != old_key:
                            continue
                    elif len(stamp_key) == 11:
                        if stamp_key != old_key[5:]:
                            continue
                    else:
                        continue
                service = record.get('Service', '')
                if (host != old_host or
                        (who_services[index] and service and who_services[index] != service)):
                    continue
            matched.add(index)
            if old_tty == 'no-tty' and tty:
                rows[index] = old_name, clean(tty, 32), old_stamp, old_host
                seen.add((old_name, clean(tty, 32)))
            return
        add(name, tty or 'session:' + (session_id or '-'), stamp, host)

    if logind_ok:
        record = {}
        for line in logind_text.splitlines() + ['']:
            if not line:
                merge(record)
                record = {}
            elif '=' in line:
                key, value = line.split('=', 1)
                record[key] = value
    if not who_ok and not logind_ok:
        note = 'session sources unavailable'
    elif not who_ok:
        note = 'logind; who unavailable'
    elif not logind_ok:
        note = 'who; logind unavailable'
    else:
        note = 'who + logind'
    if invalid:
        note += '; who partial'
    if not ctx.fixture and ctx.env.get('SSH_TTY') and ctx.env.get('SSH_CONNECTION'):
        tty = ctx.env['SSH_TTY']
        tty = tty[5:] if tty.startswith('/dev/') else tty
        connection = ctx.env['SSH_CONNECTION'].split()
        host = connection[0] if connection else '-'
        if add(data.get('USER', ''), tty, 'current SSH', host):
            note += ' + current SSH'
    data.update(SESSION_ROWS=rows, SESSIONS_NOTE=note, WHO_OK=who_ok, LOGIND_OK=logind_ok)


# ── Optional history, local updates and opt-in detail ─────────────────────────

def collect_history_updates(ctx):
    import re
    data, cfg = ctx.data, ctx.cfg
    updates = 'unknown (no readable local cache)'
    if cfg['SHOW_UPDATES']:
        path = os.path.join(ctx.fixture, 'updates') if ctx.fixture else '/var/lib/update-notifier/updates-available'
        values = []
        for line in ctx.read(path).splitlines():
            match = re.match(r'^\s*([0-9]+)\s', line)
            if match:
                values.append(match.group(1))
                if len(values) == 2:
                    break
        if values:
            updates = values[0] + ' available' + (' (%s security)' % values[1] if len(values) > 1 else '') + '; local cache'
    reboot = os.path.isfile(os.path.join(ctx.fixture, 'reboot-required') if ctx.fixture else '/run/reboot-required')
    history, security = [], []
    recent_count = cfg.get('RECENT_COUNT', 3)
    if cfg['SHOW_RECENT_LOGINS'] and recent_count and data.get('USER'):
        text, rc = ctx.observe('last', ['last', '-w', '-n', str(max(12, recent_count * 4)), '--', data['USER']])
        if rc == 0:
            for line in text.splitlines():
                if (not line or line.startswith(('wtmp', 'reboot', 'shutdown', 'runlevel'))
                        or 'still logged in' in line):
                    continue
                history.append(clean(line, 256))
                if len(history) == cfg.get('RECENT_COUNT', 3):
                    break
    if cfg['SHOW_SECURITY_DETAIL']:
        if ctx.command('fail2ban-client'):
            text, rc = ctx.observe('fail2ban', ['fail2ban-client', 'status'])
            if rc == 0:
                security += ['fail2ban jails:' + clean(line.split('Jail list:', 1)[1])
                             for line in text.splitlines() if 'Jail list:' in line]
            else:
                security.append('fail2ban detail unavailable (permission, timeout or daemon)')
        if ctx.command('docker'):
            text, rc = ctx.observe('docker', ['docker', '--host', 'unix://' + cfg['DOCKER_SOCKET'],
                                             'ps', '-a', '--format', '{{.State}}'])
            if rc == 0:
                states = [line.strip() for line in text.splitlines() if line.strip()]
                security.append('Docker: %d running / %d containers' % (states.count('running'), len(states)))
            else:
                security.append('Docker detail unavailable (permission, timeout or daemon)')
    data.update(UPDATES=updates, REBOOT=reboot, HISTORY=history, SECURITY=security)


# ── Presentation: shared cell geometry, colour policy and adaptive rows ──────

# Named foreground colours only: settings cannot inject terminal control codes.
ANSI_COLORS = dict(zip(('black', 'red', 'green', 'yellow', 'blue', 'magenta', 'cyan', 'white'), range(30, 38)))
ANSI_COLORS['default'] = 39

class _Renderer:
    """Accumulate one output string; every block shares the same cell boundaries."""
    def __init__(self, ctx):
        self.ctx, self.cfg, self.data = ctx, ctx.cfg, ctx.data
        self.width, self.margin = ctx.width, ctx.margin
        self.parts = []
        self.rst, self.bold, self.dim = ('\x1b[0m', '\x1b[1m', '\x1b[2m') if ctx.colour else ('', '', '')
        self.accent = '\x1b[%dm' % ANSI_COLORS[self.cfg['ACCENT_COLOR']] if ctx.colour else ''
        self.red, self.green, self.yellow = (('\x1b[31m', '\x1b[32m', '\x1b[33m')
                                            if ctx.colour and self.cfg['COLOR_CODED'] else (self.accent,) * 3)
        self.h, self.tl, self.tr, self.bl, self.br, self.v, self.fill, self.empty = (
            ('─', '╭', '╮', '╰', '╯', '│', '█', '░') if ctx.unicode else
            ('-', '+', '+', '+', '+', '|', '#', '.'))

    def line(self, text, colour=''):
        text = str(text)
        width = self.width
        while len(text) > width:
            piece, consumed = text[:width], width
            if ' ' in piece:
                candidate = piece.rsplit(' ', 1)[0]
                if len(candidate) >= width // 3:
                    piece, consumed = candidate, len(candidate) + 1
            self.parts.append(self.margin + colour + piece + self.rst + '\n')
            text = text[consumed:]
        self.parts.append(self.margin + colour + text + self.rst + '\n')

    def kv(self, label, value):
        self.line((label + ':').ljust(12) + ' ' + str(value))

    def panel_title(self, title, width):
        text = ('--- ' + title + ' ')[:width]
        return text.replace('---', self.h * 3, 1) + self.h * (width - len(text))

    def section(self, title):
        self.parts.append('\n' + self.margin + self.accent + self.panel_title(title, self.width) + self.rst + '\n')

    def header(self):
        inner = self.width - 2
        title = fit(clean(self.cfg['COMPANY_NAME'] + self.cfg['MOTD_SUBTITLE'], 256, True), inner).rstrip(' ')
        left = (inner - len(title)) // 2
        right = inner - len(title) - left
        # SGR dim does not clear bold. Reset at each transition so the right
        # edge has the same dim accent as the left, regardless of title style.
        border = self.rst + self.dim + self.accent
        heading = self.rst + self.bold + self.accent
        self.parts.append(self.margin + border + self.tl + self.h * inner + self.tr + self.rst + '\n')
        self.parts.append(self.margin + border + self.v + ' ' * left + heading + title + border + ' ' * right + self.v + self.rst + '\n')
        self.parts.append(self.margin + border + self.bl + self.h * inner + self.br + self.rst + '\n')

    def resource(self, label, used, total):
        if total <= 0 or used < 0:
            self.kv(label, 'unavailable')
            return
        used = min(used, total)
        percent = used * 100 // total
        colour = self.red if percent >= self.cfg['CRIT_PERCENT'] else self.yellow if percent >= self.cfg['WARN_PERCENT'] else self.green
        a, b = human(used * 1024), human(total * 1024)
        if self.width < 56:
            self.line('%s: %s / %s (%d%%)' % (label, a, b, percent))
            return
        if len(label) > 12:
            self.line(label)
            label = ''
        left = fit(label, 12) + ' ' + fit(a + ' / ' + b, 25) + ' '
        bar_width = self.width - 44
        full = percent * bar_width // 100
        self.parts.append(self.margin + left + colour + self.fill * full + self.dim + self.empty * (bar_width - full) + self.rst + ' %3d%%' % percent + self.rst + '\n')

    def services(self):
        rows = self.data.get('SERVICE_ROWS', []) if self.cfg['SHOW_SERVICES'] else []
        security = self.data.get('SECURITY', [])
        if rows or security:
            self.section('Services')
        current, used = self.margin, 0
        for label, state in rows:
            token = fit(label + ':' + ('up' if state == 'active' else state), self.width).rstrip(' ')
            colour = self.green if state == 'active' else self.red if state in ('failed', 'missing') else self.yellow
            if used and used + 2 + len(token) > self.width:
                self.parts.append(current + '\n')
                current, used = self.margin, 0
            if used:
                current += '  '
                used += 2
            current += colour + token + self.rst
            used += len(token)
        if rows:
            self.parts.append(current + '\n')
        updates = self.data.get('UPDATES', '')
        if self.cfg['SHOW_UPDATES'] and updates and not updates.startswith('unknown'):
            self.kv('Updates', updates)
        if self.data.get('REBOOT'):
            self.line('! System reboot required', self.yellow)
        for line in security:
            self.line(line)

    def process_row(self, row, kind, width):
        pid, owner, amount, command = row
        value = number(amount, 10 if kind == 'cpu' else 1024)
        return fit(pid, 7, True) + ' ' + fit(owner, 8) + ' ' + fit(value, 7, True) + ' ' + fit(command, width - 25)

    def process_linear(self, row, kind):
        pid, owner, amount, command = row
        value = number(amount, 10 if kind == 'cpu' else 1024) + ('%' if kind == 'cpu' else ' MiB')
        self.line('%s %s %s %s' % (pid, owner, value, command))

    def process_hint(self, io=False):
        import shlex
        command = 'iotop (may need sudo)' if io and self.ctx.command('iotop') else ''
        if not io:
            command = 'htop' if self.ctx.command('htop') else 'top' if self.ctx.command('top') else ''
        if not command:
            command = 'python3 ' + shlex.quote(self.ctx.source) + ' --doctor'
        self.line(('Disk I/O' if io else 'Top processes') + ': run ' + command, self.dim)

    def processes(self):
        data, cfg = self.data, self.cfg
        cpu = data.get('TOP_CPU', []) if cfg['SHOW_TOP_CPU'] else []
        ram = data.get('TOP_RAM', []) if cfg['SHOW_TOP_RAM'] else []
        io = data.get('TOP_IO', []) if cfg['SHOW_TOP_IO'] else []
        if cpu or ram:
            if self.width >= 76 and cpu and ram:
                left_width = (self.width - 2) // 2
                right_width = self.width - left_width - 2
                self.parts.append('\n' + self.margin + self.accent + self.panel_title('CPU % (lifetime avg)', left_width) + '  ' + self.panel_title('RAM (RSS MiB)', right_width) + self.rst + '\n')
                self.parts.append(self.margin + self.dim + fit('    PID USER        CPU% COMMAND', left_width) + '  ' + fit('    PID USER         MiB COMMAND', right_width) + self.rst + '\n')
                for index in range(max(len(cpu), len(ram))):
                    left = self.process_row(cpu[index], 'cpu', left_width) if index < len(cpu) else ' ' * left_width
                    right = self.process_row(ram[index], 'ram', right_width) if index < len(ram) else ' ' * right_width
                    self.parts.append(self.margin + left + '  ' + right + '\n')
            else:
                for kind, rows, title in (('cpu', cpu, 'Top CPU % (lifetime avg)'), ('ram', ram, 'Top RAM (RSS MiB)')):
                    if rows:
                        self.section(title)
                        for row in rows:
                            self.process_linear(row, kind)
        if io:
            self.section('Top disk I/O (lifetime avg MiB/s)')
            if self.width >= 66:
                self.line('    PID USER        READ/s   WRITE/s     R+W/s COMMAND', self.dim)
            for pid, owner, read_rate, write_rate, total, command in io:
                a, b, total_text = number(read_rate, 1048576), number(write_rate, 1048576), number(total, 1048576)
                if self.width >= 66:
                    text = fit(pid, 7, True) + ' ' + fit(owner, 8)
                    text += ''.join(' ' + fit(value, 9, True) for value in (a, b, total_text))
                    self.line(text + ' ' + fit(command, self.width - 47))
                else:
                    self.line('%s %s %s' % (pid, owner, command))
                    self.line('  R %s W %s R+W %s MiB/s' % (a, b, total_text))
        if cfg['SHOW_PROCESS_DIAGNOSTICS']:
            if io:
                self.line((data.get('PROCESS_NOTE') or 'I/O unavailable') + '; CPU 100%=1 logical CPU', self.dim)
            elif cpu:
                self.line('CPU 100%=1 logical CPU', self.dim)
            if data.get('PROC_PARTIAL') and not io and (cfg['SHOW_TOP_CPU'] or cfg['SHOW_TOP_RAM'] or cfg['SHOW_TOP_IO']):
                self.line('Partial process snapshot; ' + data.get('PROCESS_NOTE', 'time budget reached'), self.dim)
        if cfg['SHOW_PROCESS_HINTS']:
            if ((cfg['SHOW_TOP_CPU'] and not cpu) or (cfg['SHOW_TOP_RAM'] and not ram)
                    or (data.get('PROC_PARTIAL') and not cfg['SHOW_TOP_IO'] and (cpu or ram))):
                self.process_hint()
            elif cfg['SHOW_TOP_IO'] and (not io or data.get('PROC_PARTIAL') or data.get('IO_DENIED') or data.get('IO_INVALID')):
                self.process_hint(io=True)

    def sessions(self):
        rows, note = self.data.get('SESSION_ROWS', []), self.data.get('SESSIONS_NOTE', 'session sources unavailable')
        if not rows:
            text = 'none reported (%s)' % note if self.data.get('WHO_OK') or self.data.get('LOGIND_OK') else note
            self.kv('Sessions', text)
            return
        self.section('Current sessions (%d; %s)' % (len(rows), note))
        if self.width >= 70:
            self.line('USER         TTY          LOGIN              SOURCE', self.dim)
            for name, tty, stamp, host in rows:
                self.line(fit(name, 12) + ' ' + fit(tty, 12) + ' ' + fit(stamp, 18) + ' ' + fit(host, self.width - 45))
        else:
            for name, tty, stamp, host in rows:
                self.line('%s %s %s' % (name, tty, stamp))
                self.line('  ' + host)


def render(ctx):
    """Render the acquired snapshot without collecting data or changing the host."""
    r, d, cfg = _Renderer(ctx), ctx.data, ctx.cfg
    r.header()
    r.kv('Logged as', d.get('USER', 'unknown') + '@' + d.get('HOST', 'unknown'))
    r.kv('System', '%s | %s | %s' % (d.get('OS', 'unknown'), d.get('ARCH', 'unknown'), d.get('TYPE', 'unknown')))
    if cfg['SHOW_KERNEL']:
        r.kv('Kernel', d.get('KERNEL', 'unknown'))
    if cfg['SHOW_HARDWARE']:
        r.kv('CPU', '%s (%s logical)' % (d.get('CPU_MODEL', 'unknown'), d.get('CORES', 0)))
    r.kv('Uptime', d.get('UPTIME', 'unknown'))
    if cfg['SHOW_NETWORK']:
        r.kv('Network', d.get('IPS', 'unavailable'))
    r.kv('Load', d.get('LOAD', 'unknown'))
    memory = cfg['SHOW_MEMORY'] and d.get('MEM_TOTAL', -1) > 0 and d.get('MEM_AVAILABLE', -1) >= 0
    swap = cfg['SHOW_SWAP'] and d.get('SWAP_TOTAL', -1) >= 0 and d.get('SWAP_FREE', -1) >= 0
    storage = cfg['SHOW_STORAGE'] and (d.get('DISKS') or d.get('DRIVES'))
    if memory or swap or storage:
        r.section('Resources')
        if memory:
            r.resource('RAM', d['MEM_TOTAL'] - d['MEM_AVAILABLE'], d['MEM_TOTAL'])
        if swap:
            if d['SWAP_TOTAL']:
                r.resource('Swap', d['SWAP_TOTAL'] - d['SWAP_FREE'], d['SWAP_TOTAL'])
            else:
                r.kv('Swap', 'none configured')
        if storage:
            for mount, used, total, available in d.get('DISKS', []):
                r.resource('Root ' + mount, used, total)
            for row in d.get('DRIVES', []):
                r.kv('Disk', row)
    r.services()
    r.processes()
    if cfg['SHOW_SESSIONS']:
        r.sessions()
    if cfg['SHOW_RECENT_LOGINS'] and d.get('HISTORY'):
        r.section('Recent logins (%s)' % d.get('USER', 'unknown'))
        for row in d['HISTORY']:
            r.line(row, r.dim)
    if ctx.fixture:
        r.line('SIMULATED fixture; not measurements from your machine.', r.yellow)
    if cfg['MOTD_FOOTER']:
        r.line(clean(cfg['MOTD_FOOTER']), r.dim)
    # Leave exactly one empty terminal row between the greeting and the prompt.
    return ''.join(r.parts) + '\n'

# ---------------------------------------------------------------------------
# Explicit management. None of this runs during an automatic login.
# Two active files: this Python runtime and a small, guarded Bash profile hook.
# Backups are inactive recovery copies. Publication is atomic per file; ordinary
# exceptions trigger rollback, but a power failure is not a multi-file transaction.
# ---------------------------------------------------------------------------

_PY_MARKER = b"# WORKSHOP_MOTD_MANAGED_PYTHON_V4\n"
_SEAL_PREFIX = b"# WORKSHOP_MOTD_CODE_SHA256: "
_DEFAULTS_BEGIN = b"# BEGIN COMPANY DEFAULTS\n"
_DEFAULTS_END = b"# END COMPANY DEFAULTS\n"
_RUNTIME_PATH = "/usr/local/bin/workshop-motd.py"
_HOOK_PATH = "/etc/profile.d/workshop-motd.sh"
_LEGACY_CODE_SHA256 = "0023bf9f3410301eb6593f4c155952c991cc4c24976d295e21d1fe11c04d3574"
_RC1_CODE_SHA256 = "397970586f0228d5b2c8cb4a94c7154323c89f1d5da91e0335e4512d73dac1e4"


class ManagementError(Exception):
    """An ownership, validation or publication failure; never a login exception."""


def _digest(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _company_block(data, legacy=False):
    """Locate one editable block, without importing or executing its contents."""
    if legacy:
        begin = "# ── EDITABLE COMPANY DEFAULTS".encode("utf-8")
        end = "# ── END COMPANY DEFAULTS".encode("utf-8")
        starts = [i for i, line in enumerate(data.splitlines(True)) if line.startswith(begin)]
        ends = [i for i, line in enumerate(data.splitlines(True)) if line.startswith(end)]
        lines = data.splitlines(True)
        if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
            raise ManagementError("Missing or duplicate company defaults block.")
        a = sum(map(len, lines[:starts[0]]))
        b = sum(map(len, lines[:ends[0] + 1]))
        return a, b, b"".join(lines[starts[0] + 1:ends[0]])
    if data.count(_DEFAULTS_BEGIN) != 1 or data.count(_DEFAULTS_END) != 1:
        raise ManagementError("Expected one exact BEGIN/END COMPANY DEFAULTS block.")
    a = data.index(_DEFAULTS_BEGIN)
    end = data.index(_DEFAULTS_END)
    if a >= end:
        raise ManagementError("Company defaults block is out of order.")
    return a, end + len(_DEFAULTS_END), data[a + len(_DEFAULTS_BEGIN):end]


def _literal_defaults(data):
    import ast
    _, _, block = _company_block(data)
    parsed = ast.parse(block.decode("utf-8"), mode="exec")
    if len(parsed.body) != 1 or not isinstance(parsed.body[0], ast.Assign):
        raise ManagementError("Company defaults must contain only DEFAULTS = {...}.")
    assignment = parsed.body[0]
    if len(assignment.targets) != 1 or not isinstance(assignment.targets[0], ast.Name) or assignment.targets[0].id != "DEFAULTS":
        raise ManagementError("Company defaults must assign DEFAULTS once.")
    value = ast.literal_eval(assignment.value)
    if not isinstance(value, dict) or any(not isinstance(k, str) for k in value):
        raise ManagementError("DEFAULTS must be a literal dictionary with string keys.")
    return value


def _without_seal(data):
    lines = data.splitlines(True)
    return b"".join(line for line in lines if not line.startswith(_SEAL_PREFIX))


def _code_digest(data):
    raw = _without_seal(data)
    a, b, _ = _company_block(raw)
    return _digest(raw[:a] + raw[b:])


def _verify_python(data):
    seals = [line[len(_SEAL_PREFIX):].strip().decode("ascii", "replace")
             for line in data.splitlines() if line.startswith(_SEAL_PREFIX)]
    if _PY_MARKER not in data or len(seals) != 1 or seals[0] != _code_digest(data):
        raise ManagementError("Installed Python code changed outside COMPANY DEFAULTS; refusing to overwrite it. Review and merge the local changes first.")
    _literal_defaults(data)


def _seal_python(data):
    data = _without_seal(data)
    if _PY_MARKER not in data:
        first, sep, rest = data.partition(b"\n")
        data = first + sep + _PY_MARKER + rest
    seal = _SEAL_PREFIX + _code_digest(data).encode("ascii") + b"\n"
    first, sep, rest = data.partition(b"\n")
    return first + sep + seal + rest


def _legacy_defaults(data):
    """Read only shell literals from the reviewed V3 code; never eval/source it."""
    import shlex
    import re
    a, b, block = _company_block(data, legacy=True)
    if _digest((data[:a] + data[b:]).rstrip(b"\n") + b"\n") != _LEGACY_CODE_SHA256:
        raise ManagementError("Existing Bash hook is not the reviewed V3 RC2 code. Its code changes must be merged before migration.")
    values = {}
    pending = None
    for raw in block.decode("utf-8").splitlines():
        # Preserve shell *literals*, not the results of expansions. A safe
        # refusal is preferable to turning $USER/$(command) into printed text.
        # Backslash syntax is intentionally conservative; quote literal values.
        quote = None
        parentheses = False
        for index, char in enumerate(raw):
            if quote == "'":
                if char == "'":
                    quote = None
                continue
            if char == '"':
                quote = None if quote == '"' else '"'
            elif char == "'" and quote is None:
                quote = "'"
            elif char == "#" and quote is None and (index == 0 or raw[index - 1].isspace()):
                raw = raw[:index]
                break
            elif char in "$`\\" or (quote is None and char in ";&|<>~*?[]{}"):
                raise ManagementError("V3 defaults contain shell expansion or unsupported quoting; replace it with a literal value before migration.")
            elif quote is None and char in "()":
                parentheses = True
        if parentheses and not re.fullmatch(r"(?:[A-Z_]+=\(\)?|\))", raw.strip()):
            raise ManagementError("Unsupported shell expression in V3 defaults.")
        tokens = shlex.split(raw, comments=False, posix=True)
        if not tokens:
            continue
        if pending is not None:
            if tokens == [")"]:
                pending = None
            else:
                if any("|" not in item for item in tokens):
                    raise ManagementError("Unsupported shell expression in service defaults.")
                values[pending].extend(tokens)
            continue
        if len(tokens) != 1 or "=" not in tokens[0]:
            raise ManagementError("V3 defaults contain an unsupported shell expression.")
        key, value = tokens[0].split("=", 1)
        if key in ("SERVICE_CANDIDATES", "REQUIRED_SERVICES") and value == "(":
            pending = key
            values[key] = []
        elif key in ("SERVICE_CANDIDATES", "REQUIRED_SERVICES") and value == "()":
            values[key] = []
        elif key.startswith("SHOW_") and value in ("true", "false"):
            values[key] = value == "true"
        elif key in ("MARGIN", "MAX_WIDTH", "TOP_COUNT", "WARN_PERCENT", "CRIT_PERCENT",
                     "TOTAL_BUDGET_MS", "PROCESS_BUDGET_MS", "PROBE_TIMEOUT_MS") and value.isdigit():
            values[key] = int(value)
        else:
            values[key] = value
    if pending is not None:
        raise ManagementError("Unterminated V3 service defaults.")
    # These were the old defaults, not administrator-selected tighter limits.
    for key, previous in (("TOTAL_BUDGET_MS", 400), ("PROCESS_BUDGET_MS", 200), ("PROBE_TIMEOUT_MS", 150)):
        if values.get(key) == previous:
            values[key] = 0 if key == "PROCESS_BUDGET_MS" else 2000
    # The exact reviewed V3 code used 160; let an untouched width adopt the
    # incoming release default, as with the supported Python RC1 migration.
    if values.get("MAX_WIDTH") == 160:
        del values["MAX_WIDTH"]
    return values


def _installed_defaults(data):
    """Keep local policy; let the reviewed RC1 width default follow the release."""
    values = _literal_defaults(data)
    # Recognize the exact released code, independently of its editable defaults.
    # A custom width survives; an untouched 160 adopts the incoming default.
    if values.get("MAX_WIDTH") == 160 and _code_digest(data) == _RC1_CODE_SHA256:
        del values["MAX_WIDTH"]
    return values


def _merge_defaults(source, previous):
    import pprint
    defaults = _literal_defaults(source)
    unknown = set(previous) - set(defaults)
    if unknown:
        raise ManagementError("Cannot silently discard installed settings: " + ", ".join(sorted(unknown)))
    if all(defaults[key] == value for key, value in previous.items()):
        return source
    defaults.update(previous)
    # Validation belongs to the same function used by the normal CLI if present.
    validator = globals().get("validate_settings")
    if validator is not None:
        validator(defaults)
    a, b, _ = _company_block(source)
    replacement = (_DEFAULTS_BEGIN + b"# Preserved installed settings; edit this literal dictionary.\nDEFAULTS = " +
                   pprint.pformat(defaults, width=96, sort_dicts=False).encode("utf-8") + b"\n" + _DEFAULTS_END)
    return source[:a] + replacement + source[b:]


def _hook_text(interpreter):
    import shlex
    # Absolute paths and -I -S avoid PATH/PYTHONPATH/site customisation at login.
    command = shlex.quote(interpreter) + " -I -S " + shlex.quote(_RUNTIME_PATH) + " --show"
    return ('''# WORKSHOP_MOTD_PYTHON_HOOK_V4
# Sourced by /etc/profile; no output for local terminals or remote commands.
if [ -z "${BASH_VERSION-}" ]; then return 0 2>/dev/null || exit 0; fi
if [ "${BASH_SOURCE[0]}" = "$0" ]; then exit 0; fi
case $- in *i*) ;; *) return 0 ;; esac
[ -n "${SSH_CONNECTION-}" ] && [ -n "${SSH_TTY-}" ] && [ -t 1 ] || return 0
shopt -q login_shell || return 0
if [ "${1-}" = --prepare-login ]; then
    fastfetch() {
        case $- in
            *i*) if [ -n "${SSH_CONNECTION-}" ] && [ -n "${SSH_TTY-}" ] &&
                    [ -t 1 ] && shopt -q login_shell; then return 0; fi ;;
        esac
        command fastfetch "$@"
    }
    return 0
fi
[ "${_WORKSHOP_MOTD_SESSION-}" != "${SSH_CONNECTION}|${SSH_TTY}" ] || return 0
export _WORKSHOP_MOTD_SESSION="${SSH_CONNECTION}|${SSH_TTY}"
''' + command + " || :\n").encode("utf-8")


def _verify_hook(data):
    import shlex
    lines = data.decode("utf-8").splitlines()
    if not lines or not lines[-1].endswith(" || :"):
        raise ManagementError("Existing profile hook was modified.")
    words = shlex.split(lines[-1][:-5])
    if len(words) != 5 or words[1:] != ["-I", "-S", _RUNTIME_PATH, "--show"] or not os.path.isabs(words[0]):
        raise ManagementError("Existing profile hook has an unrecognised command.")
    if data != _hook_text(words[0]):
        raise ManagementError("Existing profile hook was modified; refusing to overwrite it.")


def _profile_block(kind):
    arg = " --prepare-login" if kind == "PREPARE" else ""
    return ("# BEGIN WORKSHOP MOTD %s V3\n" % kind +
            "[ ! -r /etc/profile.d/workshop-motd.sh ] || . /etc/profile.d/workshop-motd.sh" + arg + "\n" +
            "# END WORKSHOP MOTD %s V3\n" % kind).encode("ascii")


def _profile_dispatch(data):
    import re
    for line in data.decode("utf-8", "replace").splitlines():
        line = line.lstrip()
        if line.startswith("#"):
            continue
        if re.search(r"(?:^|[\s;])(?:\.|source)\s+['\"]?/etc/profile\.d/workshop-motd\.sh", line):
            return True
        if "for" in line and "in" in line and "/etc/profile.d/" in line and "*" in line:
            return True
        if "run-parts" in line and "--list" in line and "/etc/profile.d" in line:
            return True
    return False


def _profile_plan(data, mode):
    stripped = data
    have_prepare = False
    for kind in ("PREPARE", "FALLBACK"):
        begin = ("# BEGIN WORKSHOP MOTD %s V3" % kind).encode("ascii")
        end = ("# END WORKSHOP MOTD %s V3" % kind).encode("ascii")
        lines = stripped.splitlines()
        starts, ends = lines.count(begin), lines.count(end)
        if starts or ends:
            block = _profile_block(kind)
            if starts != 1 or ends != 1 or stripped.count(block) != 1:
                raise ManagementError("Edited, duplicate or incomplete owned %s block in /etc/profile." % kind)
            stripped = stripped.replace(block, b"", 1)
            have_prepare = have_prepare or kind == "PREPARE"
    if mode == "preserve":
        mode = "suppress" if have_prepare else "keep"
    if mode == "remove":
        return stripped
    prefix = _profile_block("PREPARE") if mode == "suppress" else b""
    if not _profile_dispatch(stripped):
        prefix += _profile_block("FALLBACK")
    return prefix + stripped


def _management_path(root, path):
    return os.path.join(root, path.lstrip("/")) if root else path


def _management_dirs(path, owner, create=False):
    """Reject symlink/untrusted directory components before managed writes."""
    import stat
    current = os.path.abspath(path)
    chain = []
    while current != os.path.dirname(current):
        chain.append(current)
        current = os.path.dirname(current)
    for item in reversed(chain):
        try:
            st = os.lstat(item)
        except FileNotFoundError:
            if not create:
                raise ManagementError("Management directory is missing: " + item)
            os.mkdir(item, 0o755)
            st = os.lstat(item)
        if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
            raise ManagementError("Refusing a symlink or non-directory: " + item)
        # /tmp is allowed only as a test root ancestor, never as a production
        # management directory; the private test root itself is checked below.
        if st.st_uid not in (0, owner) or (st.st_mode & 0o022 and item not in ("/tmp", "/var/tmp")):
            raise ManagementError("Refusing an untrusted management directory: " + item)


def _snapshot(path, owner, required=False):
    import stat
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        if required:
            raise ManagementError("Required file is missing: " + path)
        return None
    except OSError as exc:
        raise ManagementError("Cannot safely read %s: %s" % (path, exc))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != owner or st.st_mode & 0o022:
            raise ManagementError("Refusing a non-regular, foreign-owned or writable managed file: " + path)
        if st.st_size > 4 * 1024 * 1024:
            raise ManagementError("Managed file exceeds 4 MiB: " + path)
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            data = stream.read(4 * 1024 * 1024 + 1)
        if len(data) > 4 * 1024 * 1024:
            raise ManagementError("Managed file grew beyond 4 MiB: " + path)
        return (data, st.st_mode & 0o7777, st.st_uid, st.st_gid, st.st_dev, st.st_ino, st.st_mtime_ns)
    finally:
        if fd >= 0:
            os.close(fd)


def _stage_file(path, data, mode, uid, gid):
    import tempfile
    fd, temporary = tempfile.mkstemp(prefix=".workshop-stage-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            if os.geteuid() == 0:
                os.fchown(stream.fileno(), uid, gid)
            os.fsync(stream.fileno())
        return temporary
    except BaseException:
        os.unlink(temporary)
        raise


def _publish_changes(changes, snapshots, root, owner):
    """Preflight all files, back up originals, then replace with rollback."""
    import tempfile
    staged = {}
    applied = []
    backup = None
    try:
        for path, data, mode in changes:
            if data is not None:
                old = snapshots[path]
                staged[path] = _stage_file(path, data, mode, old[2] if old else owner, old[3] if old else os.getegid())
        for path, _, _ in changes:
            if _snapshot(path, owner) != snapshots[path]:
                raise ManagementError("Managed file changed during preparation: " + path)
        if any(snapshots[path] is not None for path, _, _ in changes):
            base = _management_path(root, "/var/backups/workshop-motd")
            _management_dirs(base, owner, create=True)
            os.chmod(base, 0o700)
            backup = tempfile.mkdtemp(prefix="change-", dir=base)
            for path, _, _ in changes:
                old = snapshots[path]
                if old is None:
                    continue
                relative = os.path.relpath(path, root) if root else path.lstrip("/")
                target = os.path.join(backup, relative)
                os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
                temp = _stage_file(target, old[0], old[1], old[2], old[3])
                os.replace(temp, target)
            with open(os.path.join(backup, "README.txt"), "w", encoding="utf-8") as stream:
                stream.write("Original files are stored under their absolute-path hierarchy.\n"
                             "Review before restoring. Restore runtime before enabling its hook.\n"
                             "Publication is atomic per file, not crash-atomic across all files.\n")
        for path, data, _ in changes:
            if _snapshot(path, owner) != snapshots[path]:
                raise ManagementError("Managed file changed before publication: " + path)
            if data is None:
                os.unlink(path)
            else:
                os.replace(staged[path], path)
                del staged[path]
            applied.append((path, data))
        return backup
    except BaseException as failure:
        rollback_errors = []
        for path, published in reversed(applied):
            try:
                now = _snapshot(path, owner)
                if (now[0] if now else None) != published:
                    raise ManagementError("Concurrent change prevents rollback: " + path)
                old = snapshots[path]
                if old is None:
                    os.unlink(path)
                else:
                    temp = _stage_file(path, old[0], old[1], old[2], old[3])
                    os.replace(temp, path)
            except Exception as exc:
                rollback_errors.append(str(exc))
        detail = " Rollback failed: " + "; ".join(rollback_errors) if rollback_errors else " Applied file changes were rolled back."
        if backup:
            detail += " Backup: " + backup
        raise ManagementError(str(failure) + detail) from failure
    finally:
        for temporary in staged.values():
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def _management_preflight(root):
    if not root and os.geteuid() != 0:
        raise ManagementError("Install/uninstall require root; run sudo python3 workshop-motd.py --install or --uninstall.")
    if root:
        root = os.path.abspath(root)
        _management_dirs(root, os.geteuid())
    return root, os.geteuid()



def _validate_interpreter(interpreter, owner=0):
    """A persistent login hook must not execute another user's mutable Python."""
    import stat
    current = interpreter
    executable = True
    while True:
        info = os.lstat(current)
        correct_type = stat.S_ISREG(info.st_mode) if executable else stat.S_ISDIR(info.st_mode)
        if (not correct_type or info.st_uid != owner or info.st_mode & 0o022 or
                (executable and info.st_mode & 0o6000)):
            raise ManagementError("Untrusted Python interpreter or parent: %s. Install with a root-owned system Python, for example sudo /usr/bin/python3 workshop-motd.py --install." % current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
        executable = False


def install(source, suppress="preserve", root=""):
    """Install two active files; root is an internal test seam, not a CLI flag."""
    import subprocess
    try:
        root, owner = _management_preflight(root)
        if suppress not in ("preserve", "suppress", "keep"):
            raise ManagementError("Invalid Fastfetch mode.")
        source = os.path.abspath(source)
        with open(source, "rb") as stream:
            raw = stream.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise ManagementError("Runtime source exceeds 4 MiB.")
        compile(raw, source, "exec")
        _literal_defaults(raw)
        runtime = _management_path(root, _RUNTIME_PATH)
        hook = _management_path(root, _HOOK_PATH)
        profile = _management_path(root, "/etc/profile")
        for path in (runtime, hook, profile):
            _management_dirs(os.path.dirname(path), owner, create=True)
        snapshots = {path: _snapshot(path, owner, required=path == profile) for path in (runtime, hook, profile)}
        if snapshots[runtime] is not None:
            installed = snapshots[runtime][0]
            if source != runtime:
                _verify_python(installed)
            elif _PY_MARKER not in installed:
                raise ManagementError("The installed runtime has no managed marker.")
            raw = _merge_defaults(raw, _installed_defaults(installed))
        if snapshots[hook] is not None:
            previous = snapshots[hook][0]
            if previous.startswith(b"# WORKSHOP_MOTD_PYTHON_HOOK_V4\n"):
                _verify_hook(previous)
            elif b"# WORKSHOP_MOTD_MANAGED_V1\n" in previous:
                if snapshots[runtime] is not None:
                    raise ManagementError("Both Python runtime and legacy Bash hook exist; resolve this mixed installation first.")
                raw = _merge_defaults(raw, _legacy_defaults(previous))
            else:
                raise ManagementError("Refusing to replace a foreign profile hook.")
        # Do not create a second automatic greeting over the old multi-file
        # extension. The reviewed V3 migrator owns those receipt-based removals.
        for legacy in ("/etc/profile.d/zz-motd.sh", "/etc/update-motd.d/10-system-info", "/usr/local/bin/motd-workshop"):
            if os.path.lexists(_management_path(root, legacy)):
                raise ManagementError("Legacy extension still exists at %s; migrate it with V3 first." % legacy)
        new_profile = _profile_plan(snapshots[profile][0], suppress)
        interpreter = os.path.realpath(sys.executable)
        if not os.path.isabs(interpreter) or not os.access(interpreter, os.X_OK):
            raise ManagementError("Cannot identify the running Python interpreter.")
        if not root:
            _validate_interpreter(interpreter)
        new_hook = _hook_text(interpreter)
        for label, text in (("profile", new_profile), ("hook", new_hook)):
            checked = subprocess.run(["/bin/bash", "-n"], input=text, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
            if checked.returncode:
                raise ManagementError("Bash syntax validation failed for %s: %s" % (label, checked.stderr.decode("utf-8", "replace")))
        raw = _seal_python(raw)
        changes = [(runtime, raw, 0o755), (hook, new_hook, 0o644), (profile, new_profile, snapshots[profile][1])]
        changes = [item for item in changes if snapshots[item[0]] is None or snapshots[item[0]][0] != item[1] or snapshots[item[0]][1] != item[2]]
        backup = _publish_changes(changes, snapshots, root, owner)
        print("Installed %s and %s. Open a new interactive SSH login." % (_RUNTIME_PATH, _HOOK_PATH))
        print("Interpreter: %s -I -S; edit COMPANY DEFAULTS in the installed Python file." % interpreter)
        if _profile_block("PREPARE") in new_profile:
            print("SSH Fastfetch suppression enabled; manual bypass: command fastfetch.")
        if backup:
            print("Previous files backed up: " + backup)
        return 0
    except (OSError, ValueError, SyntaxError, ManagementError, subprocess.SubprocessError) as exc:
        print("Install refused: " + str(exc), file=sys.stderr)
        return 1


def uninstall(root=""):
    try:
        root, owner = _management_preflight(root)
        runtime = _management_path(root, _RUNTIME_PATH)
        hook = _management_path(root, _HOOK_PATH)
        profile = _management_path(root, "/etc/profile")
        for path in (runtime, hook, profile):
            _management_dirs(os.path.dirname(path), owner)
        snapshots = {path: _snapshot(path, owner, required=path == profile) for path in (runtime, hook, profile)}
        if snapshots[runtime] is not None:
            _verify_python(snapshots[runtime][0])
        if snapshots[hook] is not None:
            _verify_hook(snapshots[hook][0])
        new_profile = _profile_plan(snapshots[profile][0], "remove")
        changes = []
        # Remove the gate first; no login should invoke a removed runtime.
        if snapshots[hook] is not None:
            changes.append((hook, None, 0))
        if new_profile != snapshots[profile][0]:
            changes.append((profile, new_profile, snapshots[profile][1]))
        if snapshots[runtime] is not None:
            changes.append((runtime, None, 0))
        backup = _publish_changes(changes, snapshots, root, owner)
        print("Removed Workshop MOTD runtime and hook; unrelated startup text and backups retained.")
        if backup:
            print("Previous files backed up: " + backup)
        return 0
    except (OSError, ValueError, SyntaxError, ManagementError) as exc:
        print("Uninstall refused: " + str(exc), file=sys.stderr)
        return 1


def doctor(source):
    """Static bounded startup inspection; no startup files are executed."""
    import glob
    print("Workshop MOTD %s — read-only startup diagnosis" % globals().get("VERSION", "4"))
    print("Python: %s; executable: %s" % (sys.version.split()[0], sys.executable))
    print("Runtime: %s; hook: %s" % (_RUNTIME_PATH, _HOOK_PATH))
    try:
        with open("/etc/profile", "rb") as stream:
            profile = stream.read(1048577)
    except OSError:
        profile = b""
    print("Profile: %s" % ("recognised profile.d/direct dispatch (static check)" if _profile_dispatch(profile) else "no recognised dispatch; installer adds a guarded fallback"))
    print("Fastfetch: %s" % ("suppression marker found; installer validates exact contents" if b"# BEGIN WORKSHOP MOTD PREPARE V3" in profile else "SSH suppression is not configured"))
    print("Fastfetch references (paths and line numbers only; files are not executed):")
    paths = ["/etc/profile", "/etc/bash.bashrc", "/etc/bashrc", "/etc/zsh/zprofile", "/etc/zsh/zshrc"]
    paths += sorted(glob.glob("/etc/profile.d/*.sh"))
    home = os.environ.get("HOME", "/nonexistent")
    paths += [os.path.join(home, name) for name in (".profile", ".bash_profile", ".bash_login", ".bashrc", ".zprofile", ".zshrc")]
    found = False
    for path in paths:
        if path in (_HOOK_PATH, os.path.abspath(source)):
            continue
        safe = "".join(c if " " <= c <= "~" else "?" for c in path)
        try:
            if not os.path.isfile(path):
                continue
            with open(path, "rb") as stream:
                data = stream.read(1048577)
        except OSError:
            continue
        if len(data) > 1048576:
            print("  %s: skipped file larger than 1 MiB" % safe)
            continue
        for number, line in enumerate(data.splitlines(), 1):
            if number > 10000:
                print("  %s: scan stopped at 10000 lines" % safe)
                break
            if b"fastfetch" in line:
                print("  %s:%d (reference; may be a comment or indirect call)" % (safe, number))
                found = True
    if not found:
        print("  No reference in the known startup files.")
    print("Scope: current HOME only; arbitrary sourced files, PAM and ~/.ssh/rc are not followed.")
    print("Run without sudo to inspect your own startup files.")
    return 0

# ---- Configuration, CLI and the single collection/render path ----------------
# Required keys/types are independent of the editable values. A deleted or
# misspelled setting produces a clear error before any provider or managed write.
SETTING_RANGES = {
    "TOP_COUNT": (1, 100), "MARGIN": (0, 4), "MAX_WIDTH": (20, 500),
    "WARN_PERCENT": (0, 100), "CRIT_PERCENT": (0, 100),
    "TOTAL_BUDGET_MS": (0, 60000), "PROCESS_BUDGET_MS": (0, 60000),
    "PROBE_TIMEOUT_MS": (1, 60000), "RECENT_COUNT": (0, 100),
}
SETTING_TYPES = dict.fromkeys(SETTING_RANGES, int)
SETTING_TYPES.update(dict.fromkeys((
    "SHOW_KERNEL", "SHOW_HARDWARE", "SHOW_NETWORK", "SHOW_MEMORY", "SHOW_SWAP",
    "SHOW_STORAGE", "SHOW_SERVICES", "SHOW_UPDATES", "SHOW_SESSIONS",
    "SHOW_RECENT_LOGINS", "SHOW_TOP_CPU", "SHOW_TOP_RAM", "SHOW_TOP_IO",
    "SHOW_SECURITY_DETAIL", "SHOW_PROCESS_DIAGNOSTICS", "SHOW_PROCESS_HINTS", "COLOR_CODED"), bool))
SETTING_TYPES.update(dict.fromkeys(("COMPANY_NAME", "MOTD_SUBTITLE", "COLOR", "ACCENT_COLOR", "UNICODE", "MOTD_FOOTER", "DOCKER_SOCKET"), str))
SETTING_TYPES.update(dict.fromkeys(("SERVICE_CANDIDATES", "REQUIRED_SERVICES"), list))


def setting_type(key):
    # The schema stays outside the editable block: changing a default's type
    # cannot accidentally disable validation of that setting.
    return SETTING_TYPES[key]


def validate_settings(cfg):
    """Reject mistakes before collection or installation; never eval settings."""
    for key in cfg:
        if key not in SETTING_TYPES:
            raise ValueError("unknown setting: " + str(key))
    for key in SETTING_TYPES:
        if key not in cfg:
            raise ValueError("missing setting: " + key)
        value = cfg[key]
        expected = setting_type(key)
        if expected is bool:
            if not isinstance(value, bool):
                raise ValueError(key + " must be true or false")
        elif expected is int:
            if type(value) is not int:
                raise ValueError(key + " must be an integer")
        elif expected is str:
            if not isinstance(value, str) or len(value) > 4096:
                raise ValueError(key + " must be a string of at most 4096 characters")
        elif expected is list:
            if not isinstance(value, list) or len(value) > 1000:
                raise ValueError(key + " must be a list of at most 1000 label|unit strings")
            for item in value:
                if not isinstance(item, str) or item.count("|") != 1:
                    raise ValueError(key + " entries must have label|unit format")
                label, unit = item.split("|", 1)
                if not label or len(label) > 128 or not unit or len(unit) > 255 or any(
                        char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_@.:-\\" for char in unit):
                    raise ValueError(key + " contains an invalid label/unit")
    for key, bounds in SETTING_RANGES.items():
        if not bounds[0] <= cfg[key] <= bounds[1]:
            raise ValueError("%s must be %d..%d" % (key, bounds[0], bounds[1]))
    if cfg["WARN_PERCENT"] > cfg["CRIT_PERCENT"]:
        raise ValueError("WARN_PERCENT must not exceed CRIT_PERCENT")
    for key in ("COLOR", "UNICODE"):
        if cfg[key] not in ("auto", "always", "never"):
            raise ValueError(key + " must be auto, always or never")
    if cfg['ACCENT_COLOR'] not in ANSI_COLORS:
        raise ValueError('ACCENT_COLOR must be ' + ', '.join(ANSI_COLORS))
    if not os.path.isabs(cfg['DOCKER_SOCKET']) or '\0' in cfg['DOCKER_SOCKET']:
        raise ValueError('DOCKER_SOCKET must be an absolute local Unix-socket path')
    return cfg


def set_setting(cfg, argument):
    key, separator, text = argument.partition("=")
    key = key.upper()
    if not separator or key not in SETTING_TYPES:
        raise ValueError("--set expects a known KEY=VALUE (see --dump-settings)")
    expected = setting_type(key)
    if expected is bool:
        if text.lower() not in ("true", "false"):
            raise ValueError(key + " must be true or false")
        value = text.lower() == "true"
    elif expected is int:
        if not text.isascii() or not text.isdigit() or len(text) > 8:
            raise ValueError(key + " must be a nonnegative integer")
        value = int(text)
    elif expected is list:
        import json
        try:
            value = json.loads(text)
        except (ValueError, TypeError):
            raise ValueError(key + " must be a JSON list")
    else:
        value = text
    cfg[key] = value


HELP = """Interactive Workshop MOTD {version} (Python, EXT-IT derivative)

  python3 -I -S workshop-motd.py --show       Render manually
  sudo python3 -I -S workshop-motd.py --install
  sudo python3 -I -S workshop-motd.py --uninstall
  python3 -I -S workshop-motd.py --doctor     Read-only startup diagnosis

Display and collection:
  --top N                Maximum rows per process panel (1..100; default 3)
  --timeout-ms N         Overall collection allowance (default 2000; 0 disables)
  --plain / --ascii      Disable colours / use ASCII frames
  --color MODE           auto, always, never
  --accent COLOR         Main accent: black/red/green/yellow/blue/magenta/cyan/white/default
  --no-color-coded       Use the accent instead of green/yellow/red status colours
  --unicode MODE         auto, always, never
  --width N              Terminal columns (10..500; layout max is a setting)
  --details              Enable optional fail2ban/Docker detail
  --set KEY=VALUE        Override one inline company setting for this run
  --dump-settings        Print effective settings as JSON; no collection
  --profile              Stage microseconds and diagnostics on stderr
  --set SHOW_PROCESS_DIAGNOSTICS=true  Show routine process coverage/CPU notes
  --set SHOW_PROCESS_HINTS=true        Show commands for unavailable process data
  --json                 Observations, coverage and timings as JSON
  --fixture DIR          Development data files; visibly labelled in output

Install policy:
  --suppress-fastfetch-ssh  Opt-in suppression in interactive Bash SSH logins
  --keep-fastfetch-ssh      Remove that opt-in; ordinary reinstall preserves it
  Edit the DEFAULTS block to persist company policy. Reinstall preserves local
  settings. Only the Python runtime and a small Bash SSH profile hook are active.

Automatic display: interactive Bash SSH login with a terminal, once per session.
CPU and storage I/O are lifetime averages; RSS is a current kernel snapshot.
No sampling sleeps. Two seconds is a cooperative budget, not a kernel I/O guarantee.
"""


def parse_options(argv):
    # A small flat option table avoids argparse's import cost at every SSH login.
    # Values still pass one shared strict validator; there are no abbreviations.
    cfg = dict(DEFAULTS)
    options = {"action": "show", "fixture": "", "columns": None, "profile": False,
               "suppress": "preserve", "modified": False}
    actions = {"--install": "install", "--uninstall": "uninstall", "--doctor": "doctor",
               "--version": "version", "--help": "help", "-h": "help",
               "--dump-settings": "settings", "--json": "json"}
    value_options = {"--top": "TOP_COUNT", "--timeout-ms": "TOTAL_BUDGET_MS",
                     "--color": "COLOR", "--accent": "ACCENT_COLOR", "--unicode": "UNICODE"}
    chosen_action = False
    iterator = iter(argv)
    for argument in iterator:
        if argument in actions:
            if chosen_action:
                raise ValueError("choose only one action")
            options["action"], chosen_action = actions[argument], True
        elif argument == "--show":
            if chosen_action and options["action"] != "show":
                raise ValueError("--show cannot be combined with another action")
            chosen_action = True
        elif argument in ("--suppress-fastfetch-ssh", "--keep-fastfetch-ssh"):
            if options["suppress"] != "preserve":
                raise ValueError("choose one fastfetch installation policy")
            options["suppress"] = "suppress" if argument.startswith("--suppress") else "keep"
        elif argument == "--profile":
            options["profile"] = True
        elif argument == "--no-color-coded":
            cfg['COLOR_CODED'] = False
            options['modified'] = True
        elif argument in ("--plain", "--ascii", "--details"):
            cfg[{"--plain": "COLOR", "--ascii": "UNICODE", "--details": "SHOW_SECURITY_DETAIL"}[argument]] = True if argument == "--details" else "never"
            options["modified"] = True
        elif argument in value_options or argument in ("--set", "--fixture", "--width"):
            try:
                value = next(iterator)
            except StopIteration:
                raise ValueError(argument + " requires a value")
            options["modified"] = True
            if argument == "--set":
                set_setting(cfg, value)
            elif argument in value_options:
                set_setting(cfg, value_options[argument] + "=" + value)
            elif argument == "--fixture":
                if not os.path.isdir(value):
                    raise ValueError("fixture directory does not exist")
                options["fixture"] = value
            else:
                if not value.isascii() or not value.isdigit() or len(value) > 3 or not 10 <= int(value) <= 500:
                    raise ValueError("width must be 10..500")
                options["columns"] = int(value)
        else:
            raise ValueError("unknown option: " + argument)
    validate_settings(cfg)
    if options["suppress"] != "preserve" and options["action"] != "install":
        raise ValueError("fastfetch policy options require --install")
    if options["action"] in ("install", "uninstall", "doctor", "version", "help") and (
            options["modified"] or options["profile"]):
        raise ValueError("display options do not apply to this action; edit DEFAULTS before installing")
    return cfg, options


def collect(ctx):
    """Priority process pass, stable facts, optional providers, then one renderer."""
    cfg = ctx.cfg
    if cfg["SHOW_TOP_CPU"] or cfg["SHOW_TOP_RAM"] or cfg["SHOW_TOP_IO"]:
        ctx.stage("processes", collect_processes)
    ctx.stage("capabilities", capabilities)
    ctx.stage("system", collect_system)
    if cfg["SHOW_NETWORK"]:
        ctx.stage("network", collect_network)
    if cfg["SHOW_STORAGE"]:
        ctx.stage("filesystems", collect_disks)
    if cfg["SHOW_SESSIONS"]:
        ctx.stage("sessions", collect_sessions)
    if cfg["SHOW_SERVICES"]:
        ctx.stage("services", collect_services)
    ctx.stage("history_updates", collect_history_updates)
    ctx.budget_left()  # Include deadline expiry during the final cheap collectors.
    return ctx


def profile_text(ctx):
    import json
    rows = ["stage\tmicroseconds"]
    rows.extend("%s\t%d" % item for item in ctx.profiles)
    rows.append("total\t%d" % int((time.monotonic() - ctx.started) * 1000000))
    rows.extend("# diagnostic\t" + value for value in ctx.diagnostics)
    for key in ("PROCESS_NOTE", "SESSIONS_NOTE", "SERVICES_NOTE", "UPDATES"):
        rows.append("# %s\t%s" % (key.lower(), ctx.data[key]))
    rows.append("# process_stats\t" + json.dumps(ctx.data.get("PROCESS_STATS", {}), sort_keys=True))
    rows.append("# budget\t%s; overall %d ms, processes %d ms (0=inherited)" % (
        ctx.exhausted, ctx.cfg["TOTAL_BUDGET_MS"], ctx.cfg["PROCESS_BUDGET_MS"]))
    return "\n".join(rows) + "\n"


def main(argv=None):
    if sys.version_info < MIN_PYTHON:
        print("Workshop MOTD requires Python 3.8 or newer.", file=sys.stderr)
        return 2
    if not sys.platform.startswith("linux"):
        print("Workshop MOTD V4 requires Linux procfs/sysfs.", file=sys.stderr)
        return 2
    try:
        cfg, options = parse_options(sys.argv[1:] if argv is None else argv)
        action = options["action"]
        if action == "help":
            print(HELP.format(version=VERSION), end="")
            return 0
        if action == "version":
            print(VERSION)
            return 0
        if action == "settings":
            import json
            print(json.dumps(cfg, indent=2, sort_keys=True))
            return 0
        if action in ("install", "uninstall", "doctor"):
            source = os.path.abspath(__file__)
            if action == "install":
                result = install(source, suppress=options["suppress"])
            elif action == "uninstall":
                result = uninstall()
            else:
                result = doctor(source)
            return result if isinstance(result, int) else 0
        ctx = collect(Context(cfg, options["fixture"], options["columns"]))
        if action == "json":
            import json
            print(json.dumps({"version": VERSION, "simulated": bool(ctx.fixture),
                              "data": ctx.data, "diagnostics": ctx.diagnostics,
                              "stages_us": dict(ctx.profiles), "budget_exhausted": ctx.exhausted},
                             indent=2, sort_keys=True))
        else:
            output = ctx.stage("render", render)
            # Explicit UTF-8 preserves frame glyphs under coerced locales. Plain
            # observations have already had all control characters stripped.
            sys.stdout.buffer.write(output.encode("utf-8"))
            sys.stdout.buffer.flush()
        if options["profile"]:
            sys.stderr.write(profile_text(ctx))
        return 0
    except BrokenPipeError:
        raise
    except (ValueError, OSError) as error:
        print("Workshop MOTD: " + clean(str(error), 1024), file=sys.stderr)
        return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        # A closed pager/SSH output pipe is not an installation/runtime defect.
        os._exit(0)

#                                  Apache License
#                            Version 2.0, January 2004
#                         http://www.apache.org/licenses/
# 
#    TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION
# 
#    1. Definitions.
# 
#       "License" shall mean the terms and conditions for use, reproduction,
#       and distribution as defined by Sections 1 through 9 of this document.
# 
#       "Licensor" shall mean the copyright owner or entity authorized by
#       the copyright owner that is granting the License.
# 
#       "Legal Entity" shall mean the union of the acting entity and all
#       other entities that control, are controlled by, or are under common
#       control with that entity. For the purposes of this definition,
#       "control" means (i) the power, direct or indirect, to cause the
#       direction or management of such entity, whether by contract or
#       otherwise, or (ii) ownership of fifty percent (50%) or more of the
#       outstanding shares, or (iii) beneficial ownership of such entity.
# 
#       "You" (or "Your") shall mean an individual or Legal Entity
#       exercising permissions granted by this License.
# 
#       "Source" form shall mean the preferred form for making modifications,
#       including but not limited to software source code, documentation
#       source, and configuration files.
# 
#       "Object" form shall mean any form resulting from mechanical
#       transformation or translation of a Source form, including but
#       not limited to compiled object code, generated documentation,
#       and conversions to other media types.
# 
#       "Work" shall mean the work of authorship, whether in Source or
#       Object form, made available under the License, as indicated by a
#       copyright notice that is included in or attached to the work
#       (an example is provided in the Appendix below).
# 
#       "Derivative Works" shall mean any work, whether in Source or Object
#       form, that is based on (or derived from) the Work and for which the
#       editorial revisions, annotations, elaborations, or other modifications
#       represent, as a whole, an original work of authorship. For the purposes
#       of this License, Derivative Works shall not include works that remain
#       separable from, or merely link (or bind by name) to the interfaces of,
#       the Work and Derivative Works thereof.
# 
#       "Contribution" shall mean any work of authorship, including
#       the original version of the Work and any modifications or additions
#       to that Work or Derivative Works thereof, that is intentionally
#       submitted to Licensor for inclusion in the Work by the copyright owner
#       or by an individual or Legal Entity authorized to submit on behalf of
#       the copyright owner. For the purposes of this definition, "submitted"
#       means any form of electronic, verbal, or written communication sent
#       to the Licensor or its representatives, including but not limited to
#       communication on electronic mailing lists, source code control systems,
#       and issue tracking systems that are managed by, or on behalf of, the
#       Licensor for the purpose of discussing and improving the Work, but
#       excluding communication that is conspicuously marked or otherwise
#       designated in writing by the copyright owner as "Not a Contribution."
# 
#       "Contributor" shall mean Licensor and any individual or Legal Entity
#       on behalf of whom a Contribution has been received by Licensor and
#       subsequently incorporated within the Work.
# 
#    2. Grant of Copyright License. Subject to the terms and conditions of
#       this License, each Contributor hereby grants to You a perpetual,
#       worldwide, non-exclusive, no-charge, royalty-free, irrevocable
#       copyright license to reproduce, prepare Derivative Works of,
#       publicly display, publicly perform, sublicense, and distribute the
#       Work and such Derivative Works in Source or Object form.
# 
#    3. Grant of Patent License. Subject to the terms and conditions of
#       this License, each Contributor hereby grants to You a perpetual,
#       worldwide, non-exclusive, no-charge, royalty-free, irrevocable
#       (except as stated in this section) patent license to make, have made,
#       use, offer to sell, sell, import, and otherwise transfer the Work,
#       where such license applies only to those patent claims licensable
#       by such Contributor that are necessarily infringed by their
#       Contribution(s) alone or by combination of their Contribution(s)
#       with the Work to which such Contribution(s) was submitted. If You
#       institute patent litigation against any entity (including a
#       cross-claim or counterclaim in a lawsuit) alleging that the Work
#       or a Contribution incorporated within the Work constitutes direct
#       or contributory patent infringement, then any patent licenses
#       granted to You under this License for that Work shall terminate
#       as of the date such litigation is filed.
# 
#    4. Redistribution. You may reproduce and distribute copies of the
#       Work or Derivative Works thereof in any medium, with or without
#       modifications, and in Source or Object form, provided that You
#       meet the following conditions:
# 
#       (a) You must give any other recipients of the Work or
#           Derivative Works a copy of this License; and
# 
#       (b) You must cause any modified files to carry prominent notices
#           stating that You changed the files; and
# 
#       (c) You must retain, in the Source form of any Derivative Works
#           that You distribute, all copyright, patent, trademark, and
#           attribution notices from the Source form of the Work,
#           excluding those notices that do not pertain to any part of
#           the Derivative Works; and
# 
#       (d) If the Work includes a "NOTICE" text file as part of its
#           distribution, then any Derivative Works that You distribute must
#           include a readable copy of the attribution notices contained
#           within such NOTICE file, excluding those notices that do not
#           pertain to any part of the Derivative Works, in at least one
#           of the following places: within a NOTICE text file distributed
#           as part of the Derivative Works; within the Source form or
#           documentation, if provided along with the Derivative Works; or,
#           within a display generated by the Derivative Works, if and
#           wherever such third-party notices normally appear. The contents
#           of the NOTICE file are for informational purposes only and
#           do not modify the License. You may add Your own attribution
#           notices within Derivative Works that You distribute, alongside
#           or as an addendum to the NOTICE text from the Work, provided
#           that such additional attribution notices cannot be construed
#           as modifying the License.
# 
#       You may add Your own copyright statement to Your modifications and
#       may provide additional or different license terms and conditions
#       for use, reproduction, or distribution of Your modifications, or
#       for any such Derivative Works as a whole, provided Your use,
#       reproduction, and distribution of the Work otherwise complies with
#       the conditions stated in this License.
# 
#    5. Submission of Contributions. Unless You explicitly state otherwise,
#       any Contribution intentionally submitted for inclusion in the Work
#       by You to the Licensor shall be under the terms and conditions of
#       this License, without any additional terms or conditions.
#       Notwithstanding the above, nothing herein shall supersede or modify
#       the terms of any separate license agreement you may have executed
#       with Licensor regarding such Contributions.
# 
#    6. Trademarks. This License does not grant permission to use the trade
#       names, trademarks, service marks, or product names of the Licensor,
#       except as required for reasonable and customary use in describing the
#       origin of the Work and reproducing the content of the NOTICE file.
# 
#    7. Disclaimer of Warranty. Unless required by applicable law or
#       agreed to in writing, Licensor provides the Work (and each
#       Contributor provides its Contributions) on an "AS IS" BASIS,
#       WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
#       implied, including, without limitation, any warranties or conditions
#       of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
#       PARTICULAR PURPOSE. You are solely responsible for determining the
#       appropriateness of using or redistributing the Work and assume any
#       risks associated with Your exercise of permissions under this License.
# 
#    8. Limitation of Liability. In no event and under no legal theory,
#       whether in tort (including negligence), contract, or otherwise,
#       unless required by applicable law (such as deliberate and grossly
#       negligent acts) or agreed to in writing, shall any Contributor be
#       liable to You for damages, including any direct, indirect, special,
#       incidental, or consequential damages of any character arising as a
#       result of this License or out of the use or inability to use the
#       Work (including but not limited to damages for loss of goodwill,
#       work stoppage, computer failure or malfunction, or any and all
#       other commercial damages or losses), even if such Contributor
#       has been advised of the possibility of such damages.
# 
#    9. Accepting Warranty or Additional Liability. While redistributing
#       the Work or Derivative Works thereof, You may choose to offer,
#       and charge a fee for, acceptance of support, warranty, indemnity,
#       or other liability obligations and/or rights consistent with this
#       License. However, in accepting such obligations, You may act only
#       on Your own behalf and on Your sole responsibility, not on behalf
#       of any other Contributor, and only if You agree to indemnify,
#       defend, and hold each Contributor harmless for any liability
#       incurred by, or claims asserted against, such Contributor by reason
#       of your accepting any such warranty or additional liability.
# 
#    END OF TERMS AND CONDITIONS
# 
#    APPENDIX: How to apply the Apache License to your work.
# 
#       To apply the Apache License to your work, attach the following
#       boilerplate notice, with the fields enclosed by brackets "[]"
#       replaced with your own identifying information. (Don't include
#       the brackets!)  The text should be enclosed in the appropriate
#       comment syntax for the file format. We also recommend that a
#       file or class name and description of purpose be included on the
#       same "printed page" as the copyright notice for easier
#       identification within third-party archives.
# 
#    Copyright 2026 EXT IT GmbH
# 
#    Licensed under the Apache License, Version 2.0 (the "License");
#    you may not use this file except in compliance with the License.
#    You may obtain a copy of the License at
# 
#        http://www.apache.org/licenses/LICENSE-2.0
# 
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS,
#    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#    See the License for the specific language governing permissions and
#    limitations under the License.
