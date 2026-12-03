#!/usr/bin/env python3
"""Bounded live-process stress benchmark, development only (Python 3.8+).

The runtime itself needs no compiler. This harness compiles a tiny C workload
generator so thousands of mostly sleeping processes do not each import Python.
It creates no raw-device workload, leaves no named scratch I/O file, limits the
memory holder to 64 MiB, and reaps every child. A 150 s watchdog bounds each case.

Example:
  python3 tools/stress_benchmark.py --output evidence/stress.json \
    --python /usr/bin/python3 --baseline ../standalone/workshop-motd.sh
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import select
import shutil
import statistics
import subprocess
import sys
import tempfile
import time


LOAD_C = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/select.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile sig_atomic_t stopping = 0;
static void stop(int signal_number) { (void)signal_number; stopping = 1; }

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    int count = atoi(argv[1]), loaded = atoi(argv[2]);
    if (count < 0 || count > 4096 || (loaded != 0 && loaded != 1)) return 2;
    pid_t children[4096], supervisor = getppid();
    int created = 0, fork_error = 0;
    signal(SIGTERM, stop); signal(SIGINT, stop); signal(SIGALRM, stop);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() != supervisor) return 1;
    alarm(150);
    for (int i = 0; i < count && !stopping; ++i) {
        pid_t parent = getpid(), child = fork();
        if (child < 0) { fork_error = errno; break; }
        if (child == 0) {
            signal(SIGTERM, SIG_DFL); signal(SIGINT, SIG_DFL);
            signal(SIGALRM, SIG_DFL);
            prctl(PR_SET_PDEATHSIG, SIGTERM);
            if (getppid() != parent) _exit(1);
            alarm(145);
            if (loaded && (i == 0 || i == 3)) {
                prctl(PR_SET_NAME, i == 0 ? "motd-cpu-a" : "motd-cpu-b");
                volatile uint64_t state = 1;
                for (;;) state = state * 1664525u + 1013904223u;
            }
            if (loaded && i == 1) {
                prctl(PR_SET_NAME, "motd-mem-64MiB");
                volatile char *memory = malloc(64 * 1024 * 1024);
                if (!memory) _exit(2);
                for (size_t j = 0; j < 64 * 1024 * 1024; j += 4096) memory[j] = 1;
            }
            if (loaded && i == 2) {
                prctl(PR_SET_NAME, "motd-io");
                char buffer[65536]; memset(buffer, 0x5a, sizeof buffer);
                char path[] = "motd-stress-XXXXXX";
                int fd = mkstemp(path);
                if (fd < 0) _exit(3);
                unlink(path);
                /* At most 256 MiB written/read; overwrite one 1 MiB extent. */
                for (int round = 0; round < 256; ++round) {
                    if (lseek(fd, 0, SEEK_SET) < 0) _exit(4);
                    for (int j = 0; j < 16; ++j)
                        if (write(fd, buffer, sizeof buffer) != sizeof buffer) _exit(5);
                    if (fdatasync(fd)) _exit(6);
                    (void)posix_fadvise(fd, 0, 0, POSIX_FADV_DONTNEED);
                    if (lseek(fd, 0, SEEK_SET) < 0) _exit(7);
                    for (int j = 0; j < 16; ++j)
                        if (read(fd, buffer, sizeof buffer) != sizeof buffer) _exit(8);
                    usleep(500000);
                }
                close(fd);
            }
            if (!loaded || i > 3) prctl(PR_SET_NAME, "motd-sleeper");
            for (;;) pause();
        }
        children[created++] = child;
    }
    printf("{\"created\":%d,\"fork_errno\":%d,\"leaders\":[", created, fork_error);
    for (int i = 0; i < created && i < 4; ++i)
        printf("%s%d", i ? "," : "", children[i]);
    puts("]}"); fflush(stdout);
    while (!stopping) {
        fd_set input; FD_ZERO(&input); FD_SET(0, &input);
        struct timeval timeout = {1, 0};
        int ready = select(1, &input, NULL, NULL, &timeout);
        if (ready > 0) { char ignored; if (read(0, &ignored, 1) <= 0) break; }
        if (ready < 0 && errno != EINTR) break;
    }
    for (int i = 0; i < created; ++i) kill(children[i], SIGTERM);
    for (int i = 0; i < created; ++i)
        while (waitpid(children[i], NULL, 0) < 0 && errno == EINTR) {}
    return 0;
}
'''


def read_text(path):
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return None


def visible_processes():
    with os.scandir("/proc") as entries:
        return sum(entry.name.isascii() and entry.name.isdigit() for entry in entries)


def workload_observations(description):
    observed = {}
    for pid in description["leaders"]:
        stat = read_text("/proc/%d/stat" % pid)
        if not stat:
            raise RuntimeError("workload process %d disappeared" % pid)
        state = stat[stat.rfind(") ") + 2:].split()[0]
        if state in ("Z", "X"):
            raise RuntimeError("workload process %d exited unexpectedly" % pid)
        counters = {}
        for line in (read_text("/proc/%d/io" % pid) or "").splitlines():
            key, _, value = line.partition(":")
            if value.strip().isdigit():
                counters[key] = int(value.strip())
        observed[str(pid)] = dict(stat=stat, io=counters)
    return observed


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def percentile(values, percent):
    """Nearest-rank sample quantile; P99 is generally max for fewer than100 runs."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(percent * len(ordered)) - 1)]


def summarize(rows):
    durations = [item["ms"] for item in rows]
    return dict(n=len(rows), p50_ms=statistics.median(durations),
                p95_ms=percentile(durations, .95), p99_ms=percentile(durations, .99),
                min_ms=min(durations), max_ms=max(durations),
                exits=sorted(set(item["exit"] for item in rows)),
                partial_runs=sum(bool(item["partial"]) for item in rows),
                status_unknown_runs=sum(item["partial"] is None for item in rows),
                complete_io_runs=sum(item["io_readable"] == item["io_seen"]
                                     for item in rows if item["io_seen"] is not None))


def measure(command, env):
    before = time.perf_counter_ns()
    result = subprocess.run(command, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=6)
    elapsed = (time.perf_counter_ns() - before) / 1e6
    out = result.stdout.decode("utf-8", "replace")
    err = result.stderr.decode("utf-8", "replace")
    combined = out + err
    match = re.search(r"I/O coverage (\d+)/(\d+)", combined)
    stages, process_stats = {}, None
    for line in err.splitlines():
        name, _, amount = line.partition("\t")
        if amount.isdigit():
            stages[name] = int(amount)
        elif name == '# process_stats':
            process_stats = json.loads(amount)
    timed_out = ("time budget reached" in combined or "collection allowance exhausted" in combined
                 or '# budget\tTrue;' in err)
    # Stable hides routine notes by default. No visible warning is not proof of
    # complete collection. The separate --profile invocation supplies that proof;
    # ordinary timed output keeps unknown status explicit instead of inventing it.
    partial = bool(process_stats['partial'] or timed_out) if process_stats is not None else (
        True if timed_out else False if match else None)
    row = dict(ms=elapsed, exit=result.returncode, stages_us=stages,
               partial=partial,
               io_readable=process_stats['io_readable'] if process_stats is not None else int(match.group(1)) if match else None,
               io_seen=process_stats['seen'] if process_stats is not None else int(match.group(2)) if match else None,
               process_stats=process_stats,
               stdout_bytes=len(result.stdout), stderr_bytes=len(result.stderr))
    return row, dict(stdout=out, stderr=err)


def load_begin(executable, directory, population, loaded):
    load = subprocess.Popen([str(executable), str(population), str(int(loaded))],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, cwd=directory, text=True)
    if not select.select([load.stdout], [], [], 20)[0]:
        load.terminate()
        load.wait(timeout=10)
        raise RuntimeError("load generator did not become ready")
    description = json.loads(load.stdout.readline())
    if description["created"] != population:
        load.stdin.close()
        load.wait(timeout=10)
        raise RuntimeError("requested %d real children; created %s" % (population, description))
    # Workload setup, not a delay inside the MOTD. CPU counters need some
    # elapsed runtime and the memory holder must have touched its pages.
    time.sleep(.6 if loaded else .05)
    description.update(requested=population, loaded=loaded, supervisor_pid=load.pid,
                       visible_before=visible_processes())
    return load, description


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=Path(__file__).resolve().parents[1] / "workshop-motd.py")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--python", action="append", dest="pythons")
    parser.add_argument("--populations", default="0,100,1000,4000")
    parser.add_argument("--loaded-populations", default="1000,4000")
    parser.add_argument("--repeats", type=int, default=50)
    parser.add_argument("--baseline-repeats", type=int, default=10)
    parser.add_argument("--capture-dir", type=Path,
                        help="Capture an actual80x50 PTY under the first loaded case")
    parser.add_argument("--single-cpu", action="store_true",
                        help="Pin this benchmark and all children to one allowed CPU")
    parser.add_argument("--pty-repeats", type=int, default=0,
                        help="Additional color80x50 PTY timings in the first loaded case")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (not 1 <= args.repeats <= 200 or not 1 <= args.baseline_repeats <= 100 or
            not 0 <= args.pty_repeats <= 200):
        parser.error("repeat counts must be bounded")
    populations = [int(value) for value in args.populations.split(",") if value]
    loaded_populations = [int(value) for value in args.loaded_populations.split(",") if value]
    if any(value < 0 or value > 4096 for value in populations + loaded_populations):
        parser.error("process populations must be0..4096")
    if args.single_cpu:
        allowed = os.sched_getaffinity(0)
        os.sched_setaffinity(0, {min(allowed)})
    compiler = shutil.which("cc") or shutil.which("gcc")
    if not compiler:
        parser.error("this development harness requires cc or gcc")
    runtime = args.runtime.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, LC_ALL="C", LANG="C", TERM="xterm-256color")
    common = ["--show", "--plain", "--ascii", "--width", "80"]
    report = dict(schema=1, started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  runtime_sha256=digest(runtime), environment=dict(
                      uname=list(os.uname()), uid=os.getuid(),
                      affinity_cpus=len(os.sched_getaffinity(0)),
                      cpu_model=next((line.split(":", 1)[1].strip() for line in
                                      (read_text("/proc/cpuinfo") or "").splitlines()
                                      if line.startswith("model name")), "unknown"),
                      meminfo=read_text("/proc/meminfo"),
                      cgroup=read_text("/proc/self/cgroup"),
                      cgroup_pids_max=read_text("/sys/fs/cgroup/pids.max"),
                      cgroup_cpu_max=read_text("/sys/fs/cgroup/cpu.max"),
                      loadavg=read_text("/proc/loadavg")), candidates={}, cases=[])
    rng = random.Random(20261202)
    with tempfile.TemporaryDirectory(prefix="motd-stress-") as temp:
        directory = Path(temp)
        source, executable = directory / "load.c", directory / "load"
        source.write_text(LOAD_C)
        subprocess.run([compiler, "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
                        str(source), "-o", str(executable)], check=True)
        report["load_source_sha256"] = digest(source)
        frozen_runtime = directory / "workshop-motd.py"
        frozen_runtime.write_bytes(runtime.read_bytes())
        if digest(frozen_runtime) != report["runtime_sha256"]:
            raise RuntimeError("runtime changed while the benchmark was starting")
        for python in args.pythons or [sys.executable]:
            version = subprocess.check_output([python, "-V"], stderr=subprocess.STDOUT, text=True).strip()
            for top in (1, 3):
                name = "%s K=%d" % (version, top)
                report["candidates"][name] = dict(
                    command=[python, "-I", "-S", str(frozen_runtime)] + common + ["--top", str(top)],
                    repetitions=args.repeats, kind="python", executable=os.path.realpath(python))
        if args.baseline:
            baseline = args.baseline.resolve()
            report["baseline_sha256"] = digest(baseline)
            report["candidates"]["RC2 Bash original budgets"] = dict(
                command=["bash", str(baseline)] + common,
                repetitions=args.baseline_repeats, kind="baseline")
            relaxed = directory / "rc2-2seconds.sh"
            text = baseline.read_text()
            for old, new in (("TOTAL_BUDGET_MS=400", "TOTAL_BUDGET_MS=2000"),
                             ("PROCESS_BUDGET_MS=200", "PROCESS_BUDGET_MS=2000"),
                             ("PROBE_TIMEOUT_MS=150", "PROBE_TIMEOUT_MS=2000")):
                if old not in text:
                    raise RuntimeError("baseline configuration differs: " + old)
                text = text.replace(old, new, 1)
            relaxed.write_text(text)
            report["relaxed_baseline_sha256"] = digest(relaxed)
            report["candidates"]["RC2 Bash 2s budgets"] = dict(
                command=["bash", str(relaxed)] + common,
                repetitions=args.baseline_repeats, kind="baseline")
        cases = [(count, False) for count in populations] + [(count, True) for count in loaded_populations]
        captured = False
        pty_measured = False
        for population, loaded in cases:
            load, case = load_begin(executable, directory, population, loaded)
            case.update(measurements={name: [] for name in report["candidates"]},
                        samples={}, profiles={})
            started = time.monotonic()
            print("case: %d real children, loaded=%s, visible=%d" %
                  (population, loaded, case["visible_before"]), flush=True)
            try:
                case["workload_before"] = workload_observations(case)
                # Separate diagnostic invocation records stages without adding
                # --profile's formatting/import cost to the timed greeting.
                # Each candidate then gets one excluded normal warmup.
                for name, candidate in report["candidates"].items():
                    row, sample = measure(candidate["command"] + ["--profile"], env)
                    case["profiles"][name] = dict(measurement=row, output=sample)
                    measure(candidate["command"], env)
                for repetition in range(max(c["repetitions"] for c in report["candidates"].values())):
                    names = list(report["candidates"])
                    rng.shuffle(names)
                    for name in names:
                        candidate = report["candidates"][name]
                        if repetition >= candidate["repetitions"]:
                            continue
                        if load.poll() is not None or time.monotonic() - started > 130:
                            raise RuntimeError("workload watchdog ended; case is incomplete")
                        row, sample = measure(candidate["command"], env)
                        case["measurements"][name].append(row)
                        case["samples"].setdefault(name, sample)
                if loaded and args.pty_repeats and not pty_measured:
                    import importlib.util
                    spec = importlib.util.spec_from_file_location(
                        "motd_pty_capture", Path(__file__).with_name("capture.py"))
                    capture_module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(capture_module)
                    candidate_name = next(name for name, candidate in report["candidates"].items()
                                          if candidate["kind"] == "python" and name.endswith("K=3"))
                    command = [part for part in report["candidates"][candidate_name]["command"]
                               if part not in ("--plain", "--ascii")]
                    pty_rows = []
                    first_raw = None
                    for repetition in range(args.pty_repeats):
                        raw, elapsed = capture_module.capture(command, 80, 50)
                        if first_raw is None:
                            first_raw = raw.decode("utf-8", "replace")
                        match = re.search(rb"I/O coverage (\d+)/(\d+)", raw)
                        pty_rows.append(dict(ms=elapsed * 1000, exit=0,
                                             partial=True if b"time budget reached" in raw else False if match else None,
                                             io_readable=int(match.group(1)) if match else None,
                                             io_seen=int(match.group(2)) if match else None))
                    case["pty"] = dict(candidate=candidate_name, command=command,
                                       columns=80, rows=50, color=True, first_ansi=first_raw,
                                       measurements=pty_rows, summary=summarize(pty_rows))
                    pty_measured = True
                case["visible_after"] = visible_processes()
                case["workload_after"] = workload_observations(case)
                case["elapsed_seconds"] = time.monotonic() - started
                case["summary"] = {name: summarize(rows) for name, rows in case["measurements"].items()}
                report["cases"].append(case)
                args.output.write_text(json.dumps(report, indent=2) + "\n")
                if loaded and args.capture_dir and not captured:
                    label = ("LIVE test environment; %d real child processes, two busy CPU workers, "
                             "64 MiB memory holder and bounded scratch-file I/O. "
                             "Block I/O accounting may be unavailable in this environment." % population)
                    capture = Path(__file__).with_name("capture.py")
                    subprocess.run([sys.executable, str(capture), "--script", str(frozen_runtime),
                                    "--out", str(args.capture_dir.resolve()), "--prefix", "loaded",
                                    "--size", "80x50", "--label", label], check=True, timeout=20)
                    case["capture_directory"] = str(args.capture_dir.resolve())
                    captured = True
                for name, summary in case["summary"].items():
                    print("  %s: P50 %.3fms P95 %.3fms P99 %.3fms; observed partial %d, unknown %d/%d" %
                          (name, summary["p50_ms"], summary["p95_ms"], summary["p99_ms"],
                           summary["partial_runs"], summary["status_unknown_runs"], summary["n"]), flush=True)
            finally:
                if load.stdin:
                    load.stdin.close()
                try:
                    load.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    load.terminate()
                    load.wait(timeout=10)
                if any(Path("/proc", str(pid)).exists() for pid in case["leaders"]):
                    raise RuntimeError("workload child remains after cleanup")
        report["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        report["visible_after_all_cleanup"] = visible_processes()
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
