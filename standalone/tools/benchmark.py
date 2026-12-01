#!/usr/bin/env python3
"""Development-only, real-PTY latency/resource benchmark for Workshop MOTD.

Production has no Python dependency. This harness creates only bounded temporary
fixtures, never installs a greeting, and never runs a disk workload. The optional
upstream comparison uses an isolated /etc overlay and an unmodified native script.
"""
import argparse
import contextlib
from datetime import datetime, timezone
import errno
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import pty
import re
import selectors
import shutil
import signal
import socket
import struct
import tempfile
import termios
import time

ROOT = Path(__file__).resolve().parents[1]
ANSI = re.compile(rb"\x1b\[[0-?]*[ -/]*[@-~]")


def capture(command, timeout=12, env=None):
    """Execute with stdout on an 80x50 PTY; collect real wait4 resources.

    Wall time includes harness fork/exec/PTY setup completion. Resource usage is
    kernel wait4 accounting for the child and its reaped descendants. ru_maxrss
    is the maximum reported RSS, not the sum of concurrent child RSS values.
    """
    master, slave = pty.openpty()
    err_read, err_write = os.pipe()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 80, 0, 0))
    child_env = os.environ.copy()
    child_env.update(TERM="xterm-256color", LANG="C.UTF-8", LC_ALL="C.UTF-8", COLUMNS="80", LINES="50")
    child_env.pop("NO_COLOR", None)
    if env:
        child_env.update(env)
    started = time.perf_counter_ns()
    pid = os.fork()
    if pid == 0:
        try:
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
            os.dup2(slave, 0)
            os.dup2(slave, 1)
            os.dup2(err_write, 2)
            for fd in (master, slave, err_read, err_write):
                if fd > 2:
                    os.close(fd)
            os.execvpe(command[0], command, child_env)
        except Exception as exc:
            os.write(2, (str(exc) + "\n").encode())
            os._exit(127)
    os.close(slave)
    os.close(err_write)
    streams = {master: bytearray(), err_read: bytearray()}
    selector = selectors.DefaultSelector()
    for fd in streams:
        os.set_blocking(fd, False)
        selector.register(fd, selectors.EVENT_READ)
    reaped = None
    killed = False
    try:
        while selector.get_map() or reaped is None:
            if (time.perf_counter_ns() - started) / 1e9 > timeout and not killed:
                os.killpg(pid, signal.SIGKILL)
                killed = True
            for key, _ in selector.select(0.002):
                fd = key.fd
                try:
                    chunk = os.read(fd, 65536)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    chunk = b""
                if chunk:
                    streams[fd].extend(chunk)
                    if sum(map(len, streams.values())) > 2 * 1024 * 1024:
                        os.killpg(pid, signal.SIGKILL)
                        killed = True
                else:
                    selector.unregister(fd)
            if reaped is None:
                result = os.wait4(pid, os.WNOHANG)
                if result[0]:
                    reaped = result
    finally:
        selector.close()
        for fd in streams:
            os.close(fd)
        if reaped is None:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            reaped = os.wait4(pid, 0)
    finished = time.perf_counter_ns()
    _, status, usage = reaped
    output, errors = bytes(streams[master]), bytes(streams[err_read])
    result = {
        "wall_ms": (finished - started) / 1e6,
        "user_ms": usage.ru_utime * 1000,
        "system_ms": usage.ru_stime * 1000,
        "peak_rss_KiB": usage.ru_maxrss,
        "output_bytes": len(output),
        "output_lines": output.count(b"\n"),
        "exit_code": os.waitstatus_to_exitcode(status),
        "timed_out": killed,
    }
    return result, output, errors


def percentile(values, probability):
    """Linear interpolation of sorted observations; retain raw samples too."""
    values = sorted(values)
    position = (len(values) - 1) * probability
    lo = math.floor(position)
    hi = math.ceil(position)
    return values[lo] + (values[hi] - values[lo]) * (position - lo)


def summary(rows):
    values = [row["wall_ms"] for row in rows]
    return {
        "runs": len(rows), "median_ms": percentile(values, .5),
        "p95_ms": percentile(values, .95), "p99_ms": percentile(values, .99),
        "min_ms": min(values), "max_ms": max(values),
        "median_user_ms": percentile([r["user_ms"] for r in rows], .5),
        "median_system_ms": percentile([r["system_ms"] for r in rows], .5),
        "max_reported_rss_KiB": max(r["peak_rss_KiB"] for r in rows),
        "median_output_bytes": percentile([r["output_bytes"] for r in rows], .5),
        "all_exit_zero": all(r["exit_code"] == 0 and not r["timed_out"] for r in rows),
    }


def series(command, count):
    rows = []
    for _ in range(count):
        row, output, errors = capture(command)
        if row["exit_code"] or row["timed_out"] or not output.strip() or errors.strip():
            raise RuntimeError(f"Benchmark command failed: {command}\n{row}\n{errors.decode(errors='replace')}")
        rows.append(row)
    return {"summary": summary(rows), "raw_runs": rows}


def profile_series(command, count=20):
    stages = {}
    rows = []
    for _ in range(count):
        row, output, errors = capture(command + ["--profile"])
        if row["exit_code"] or not output.strip():
            raise RuntimeError("Profile run failed: " + errors.decode(errors="replace"))
        rows.append(row)
        for line in errors.decode().splitlines():
            fields = line.split("\t")
            if len(fields) == 2 and fields[1].isdigit():
                stages.setdefault(fields[0], []).append(int(fields[1]) / 1000)
    return {"summary": summary(rows), "stages": {name: {
        "median_ms": percentile(values, .5), "p95_ms": percentile(values, .95),
        "min_ms": min(values), "max_ms": max(values), "raw_ms": values,
    } for name, values in stages.items()}}


@contextlib.contextmanager
def upstream_environment(upstream):
    """Mirror /etc with symlinks and override only motd.conf, never host files."""
    if not shutil.which("bwrap"):
        yield None
        return
    with tempfile.TemporaryDirectory(prefix=".benchmark-baseline-", dir=ROOT) as directory:
        mirror = Path(directory) / "etc"
        mirror.mkdir()
        for entry in Path("/etc").iterdir():
            if entry.name not in ("motd.conf", "hosts", "nsswitch.conf"):
                # Relocating /etc/os-release's relative ../usr/lib target
                # would break it. Resolve top-level symlinks in the host
                # namespace; ordinary entries retain the private read-only
                # backing mount. Both commands receive this exact view.
                target = str(entry.resolve()) if entry.is_symlink() else "/tmp/motd-host-etc/" + entry.name
                (mirror / entry.name).symlink_to(target)
        # This environment denies creating a network namespace. Disable the
        # upstream HTTP probe and make hostname resolution strictly local.
        (mirror / "hosts").write_text("127.0.0.1 localhost\n127.0.1.1 " + socket.gethostname() + "\n::1 localhost\n")
        nss = Path("/etc/nsswitch.conf").read_text()
        (mirror / "nsswitch.conf").write_text(re.sub(r"^hosts:.*$", "hosts: files", nss, flags=re.MULTILINE))
        (mirror / "motd.conf").write_text('''COMPANY_NAME="Interactive"
MOTD_SUBTITLE=" | Workshop"
MOTD_VERBOSE=true
MOTD_MIN_WIDTH=74
MOTD_PUBIP_URL=""
MOTD_SHOW_SERVICES=true
MOTD_SHOW_UPDATES=true
MOTD_SHOW_RECENT_LOGINS=true
MOTD_SECURITY_PRIV_ONLY=false
''')
        prefix = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
                  "--ro-bind", "/", "/", "--dev-bind", "/dev", "/dev", "--tmpfs", "/tmp", "--ro-bind", "/etc", "/tmp/motd-host-etc", "--ro-bind", str(mirror), "/etc", "--"]
        yield prefix


@contextlib.contextmanager
def scale_fixture(count):
    original = ROOT / "tests/fixtures/workshop"
    with tempfile.TemporaryDirectory(prefix="motd-benchmark-scale-") as directory:
        target = Path(directory) / "fixture"
        shutil.copytree(original, target)
        proc = target / "proc"
        for entry in proc.iterdir():
            if entry.name.isdigit():
                shutil.rmtree(entry)
        # Shared immutable status/io files keep fixture contents well below
        # a few MiB. Each stat record must retain its distinct PID.
        (proc / "scale-status").write_text("Uid:\t1000\t1000\t1000\t1000\n")
        (proc / "scale-io").write_text("read_bytes: 104857600\nwrite_bytes: 52428800\n")
        up = int(float((proc / "uptime").read_text().split()[0]))
        fields = ["S", "1", "1", "1", "0", "-1", "0", "0", "0", "0", "0", "0", "0", "0", "0", "20", "0", "1", "0", str((up - 120) * 100), "1048576", "256"]
        ps = []
        for index in range(count):
            pid = 10000 + index
            child = proc / str(pid)
            child.mkdir()
            (child / "stat").write_text(f"{pid} (scale-job) {' '.join(fields)}\n")
            (child / "status").symlink_to("../scale-status")
            (child / "io").symlink_to("../scale-io")
            ps.append(f"{pid} 1000 {index % 100}.0 {1024 + index} 120 scale-job\n")
        (target / "ps").write_text("".join(ps))
        size = sum(p.stat().st_size for p in target.rglob("*") if p.is_file() and not p.is_symlink())
        yield target, size


def syscall_counts(command):
    if not shutil.which("strace"):
        return {"available": False}
    with tempfile.TemporaryDirectory(prefix="motd-strace-") as directory:
        path = Path(directory) / "syscalls.txt"
        row, output, errors = capture(["strace", "-f", "-c", "-o", str(path)] + command)
        text = path.read_text() if path.exists() else ""
        if row["exit_code"] != 0:
            return {"available": False, "reason": errors.decode(errors="replace")[:1000]}
        calls = {}; successes = {}
        for line in text.splitlines():
            parts = line.split()
            if len(parts) >= 5 and re.fullmatch(r"[a-z0-9_]+", parts[-1]) and parts[-1] != "total":
                try:
                    calls[parts[-1]] = int(parts[3])
                    successes[parts[-1]] = int(parts[3]) - (int(parts[4]) if len(parts) == 6 else 0)
                except (ValueError, IndexError):
                    pass
        return {"available": True, "counts": calls,
                "process_creation_calls": sum(calls.get(x, 0) for x in ("clone", "clone3", "fork", "vfork")),
                "processes_created_after_launch": sum(successes.get(x, 0) for x in ("clone", "clone3", "fork", "vfork")),
                "exec_calls": sum(calls.get(x, 0) for x in ("execve", "execveat")),
                "raw_summary": text,
                "timing_note": "strace run is separate and excluded from performance distributions"}


def environment():
    os_release = {}
    for line in Path("/etc/os-release").read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep:
            os_release[key] = value.strip('"')
    cpu = "unknown"
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            cpu = line.partition(":")[2].strip()
            break
    return {"os": os_release.get("PRETTY_NAME"), "kernel": platform.release(), "architecture": platform.machine(),
            "cpu_model": cpu, "logical_cpus_visible": os.cpu_count(), "euid": os.geteuid(),
            "processes_visible_before_benchmark": len([p for p in Path("/proc").iterdir() if p.name.isdigit()]),
            "terminal": "80 columns x 50 rows; real PTY; xterm-256color; C.UTF-8",
            "location": "ChatGPT execution workspace; not the Interactive workshop machine"}


def coverage_observation(plain):
    coverage = re.search(r"I/O coverage\s+(\d+/\d+)", plain)
    items = ["I/O coverage " + coverage.group(1)] if coverage else []
    if "budget reached" in plain:
        items.append("collection budget reached")
    return "; ".join(items) or "No coverage status in output"


def markdown(data):
    native = data["native_warm"]["summary"]
    lines = ["# Workshop MOTD benchmark", "", f"Runtime SHA-256: `{data['runtime_sha256']}`.", "",
             f"Measured at {data['measured_at_utc']}.", "",
             "Measurements were taken in the execution workspace described below. They are not predictions or measurements of an Interactive workshop host.", "",
             "## End-to-end runtime", "", "Each command wrote actual coloured output to an 80×50 pseudo-terminal. The timing includes launch, collection and terminal output; it excludes PNG rendering. It does not include SSH authentication or network latency.", "",
             "| Series | Runs | Median ms | P95 ms | P99 ms | Min ms | Max ms |", "|---|---:|---:|---:|---:|---:|---:|"]
    for name, series in [("Standalone, ordinary user", data["native_warm"]),
                         ("Standalone, isolated comparison", data.get("paired_new")),
                         ("Unmodified EXT-IT, isolated comparison", data.get("paired_upstream"))]:
        if series:
            s = series["summary"]
            lines.append(f"| {name} | {s['runs']} | {s['median_ms']:.3f} | {s['p95_ms']:.3f} | {s['p99_ms']:.3f} | {s['min_ms']:.3f} | {s['max_ms']:.3f} |")
    lines += ["", f"First recorded standalone run: **{data['first_run']['wall_ms']:.3f} ms**. This is a first invocation in this benchmark, not a cold-cache guarantee; caches were not dropped.", "",
              f"Warm median CPU time: **{native['median_user_ms']:.3f} ms user + {native['median_system_ms']:.3f} ms system**. Maximum reported `wait4` RSS: **{native['max_reported_rss_KiB']} KiB**. RSS is the kernel-reported maximum for the launched command/its reaped descendants, not the sum of all concurrent processes; harness launch also contributes overhead.", "",
              f"A separate ten-run empty-Bash launch control measured {data['launch_control']['summary']['median_ms']:.3f} ms median and {data['launch_control']['summary']['max_reported_rss_KiB']} KiB maximum reported RSS. This demonstrates the harness/process-launch measurement floor. Those values were not subtracted from the MOTD results; the RSS figure is not a claim about isolated Bash memory consumption.", "",
              "## Individual stages", "", "Twenty instrumented runs used `--profile`. Stage timestamps use the runtime's clock and exclude initial Bash parsing; the parent harness independently measures monotonic wall time. Profile output and bookkeeping have a small additional cost. Stages are serial, so their values should not be added to a separately measured wall distribution.", "",
              "| Stage | Median ms | P95 ms |", "|---|---:|---:|"]
    for name, stage in data["profile"]["stages"].items():
        lines.append(f"| {name} | {stage['median_ms']:.3f} | {stage['p95_ms']:.3f} |")
    lines += ["", "## Process-count scaling", "", "These are deterministic fixtures, not thousands of live processes. The real collector reads the synthetic proc files. Temporary fixture files are removed after each case. CPU/RAM retain captured rows while I/O stops when its cooperative budget is exhausted. Coverage is from one additional capture after the five timing runs; the exact readable count varies with scheduling.", "",
              "| Processes | Fixture bytes | Median ms | P95 ms | Budget/coverage observation |", "|---:|---:|---:|---:|---|"]
    for item in data["scaling"]:
        s = item["series"]["summary"]
        lines.append(f"| {item['processes']} | {item['fixture_content_bytes']} | {s['median_ms']:.3f} | {s['p95_ms']:.3f} | {item['observation'].replace('|', '/')} |")
    trace = data["syscalls"]
    lines += ["", "## Process and syscall overhead", ""]
    if trace.get("available"):
        lines += [f"A separate `strace -f -c` run recorded **{trace['processes_created_after_launch']} successful process creations after the initial command launch**, **{trace['process_creation_calls']} process-creation syscall attempts** and **{trace['exec_calls']} exec syscall attempts**. Failed attempts are included in the attempt totals. The complete table is in `evidence/benchmark.json`. Instrumented timing is excluded from the latency results.", ""]
    else:
        lines += ["strace was unavailable or not permitted; no syscall-count claim is made.", ""]
        if trace.get("reason"):
            lines += ["Observed tracing failure:", "", "```text", trace["reason"].strip(), "```", ""]
    lines += ["## Comparison boundaries", ""] + ["- " + x for x in data["limitations"]]
    lines += ["", "## Environment", "", "| Field | Recorded value |", "|---|---|"]
    lines += [f"| {key} | {value} |" for key, value in data["environment"].items()]
    lines += ["", "## Reproduce", "", "```bash", "python3 tools/benchmark.py --runs 100 --upstream ../ext-it-motd/motd/10-system-info.sh", "```", "", "The benchmark is development tooling. Neither it nor Python is installed by the standalone MOTD.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", type=Path, default=ROOT / "workshop-motd.sh")
    parser.add_argument("--upstream", type=Path, default=ROOT.parent / "ext-it-motd/motd/10-system-info.sh")
    parser.add_argument("--runs", type=int, default=100)
    parser.add_argument("--baseline-runs", type=int, default=20)
    parser.add_argument("--scale", type=int, nargs="*", default=[1000, 4096])
    args = parser.parse_args()
    if not 100 <= args.runs <= 1000:
        parser.error("--runs must be 100..1000")
    if any(n < 1 or n > 10000 for n in args.scale):
        parser.error("Scale fixtures must be 1..10000 processes")
    runtime = args.script.resolve()
    digest = hashlib.sha256(runtime.read_bytes()).hexdigest()
    command = ["bash", "--noprofile", "--norc", str(runtime), "--show"]
    first, output, errors = capture(command)
    if first["exit_code"] or not output.strip():
        raise SystemExit("Runtime failed: " + errors.decode(errors="replace"))
    report = {"runtime_sha256": digest, "measured_at_utc": datetime.now(timezone.utc).isoformat(), "environment": environment(), "first_run": first,
              "timing_method": "Python perf_counter_ns around fork/exec through wait4 and PTY drain; actual ANSI stdout; separate stderr pipe",
              "native_warm": series(command, args.runs), "profile": profile_series(command), "scaling": [],
              "launch_control": series(["bash", "--noprofile", "--norc", "-c", "printf 'launch baseline\\n'"], 10),
              "limitations": ["Execution workspace measurements; target workshop hardware, services and workloads may differ.",
                              "No cache dropping; first-run values are not guaranteed cold-cache measurements.",
                              "PTY-to-completion timing excludes SSH authentication, network latency and client drawing.",
                              "The native baseline has fewer features: no current-session table or process rankings. Its default detailed security/apt fallback behaviour is retained.",
                              "The paired upstream comparison adds the same bubblewrap launch and user namespace setup to both commands; compare paired rows with one another.",
                              "Network namespace setup is unavailable here (NETLINK_ROUTE denied). Public-IP lookup is explicitly disabled; private hosts/nsswitch files force hostname resolution through files. Host files remain read-only.",
                              "The retired Python extension is omitted because it depends on installed root-owned sampler state and would not be a like-for-like clean runtime comparison.",
                              "Cooperative collection budgets are not hard kernel-I/O deadlines; large captured process lists still incur ranking/formatting work."]}
    print("100+ standalone runs and stage profiling complete", flush=True)
    if args.upstream.is_file():
        with upstream_environment(args.upstream) as prefix:
            if prefix:
                report["upstream_sha256"] = hashlib.sha256(args.upstream.read_bytes()).hexdigest()
                report["paired_new"] = series(prefix + command, args.baseline_runs)
                report["paired_upstream"] = series(prefix + ["bash", str(args.upstream.resolve())], args.baseline_runs)
            else:
                report["limitations"].append("bubblewrap unavailable: upstream comparison omitted.")
    for count in args.scale:
        with scale_fixture(count) as (fixture, content_bytes):
            scale_command = command + ["--fixture", str(fixture)]
            sampled = series(scale_command, 5)
            _, output, errors = capture(scale_command)
            plain = ANSI.sub(b"", output).decode(errors="replace")
            observation = coverage_observation(plain)
            report["scaling"].append({"processes": count, "fixture_content_bytes": content_bytes,
                                      "series": sampled, "observation": observation})
        print(f"Scale fixture {count} complete and removed", flush=True)
    report["syscalls"] = syscall_counts(command)
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != digest:
        raise SystemExit("Runtime changed while benchmarking; no final evidence published. Rerun after the version is fixed.")
    evidence = ROOT / "evidence/benchmark.json"
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(json.dumps(report, indent=2) + "\n")
    (ROOT / "benchmark-results.md").write_text(markdown(report))
    print(json.dumps({"runtime_sha256": digest, "standalone": report["native_warm"]["summary"],
                      "paired_upstream": report.get("paired_upstream", {}).get("summary"),
                      "scaling": [{"processes": x["processes"], "summary": x["series"]["summary"], "observation": x["observation"]} for x in report["scaling"]]}, indent=2))


if __name__ == "__main__":
    main()
