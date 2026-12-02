#!/usr/bin/env python3
"""Development-only checks for the production Bash process collector.

Run tests: python3 tests/test-processes.py
Start bounded real loads for a live preview: python3 tests/test-processes.py --live-load 15
Only temporary regular files are written. No device or cache-dropping operation.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
FRAGMENT = ROOT / ".work/processes.sh"
FIXTURE = ROOT / "tests/fixtures/workshop"
BASE_UPTIME = int(float((FIXTURE / "proc/uptime").read_text().split()[0]))
BASE_START = (BASE_UPTIME - 120) * 100

BOOT = r'''
export LC_ALL=C
set -u
wm_clean() { REPLY=${1//[^ -~]/?}; REPLY=${REPLY//|/?}; REPLY=${REPLY:0:${2:-64}}; }
wm_budget_left() {
    if [[ ${BUDGET_CALL_LIMIT:-} ]]; then
        BUDGET_CALLS=$((BUDGET_CALLS + 1))
        (( BUDGET_CALLS <= BUDGET_CALL_LIMIT ))
    else return 0; fi
}
wm_run() {
    local limit=$1 duration; shift
    printf -v duration '%d.%03d' "$((limit / 1000))" "$((limit % 1000))"
    WM_OUT=$(timeout -k .05s "$duration" "$@" 2>/dev/null); WM_RC=$?
    return "$WM_RC"
}
'''
TAIL = r'''
printf 'META\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$WM_PROC_COUNT" "$WM_IO_READABLE" "$WM_IO_DENIED" "$WM_IO_RACED" "$WM_IO_INVALID" "$WM_PROC_PARTIAL" "$WM_PROCESS_SOURCE_OK"
printf 'NOTE\t%s\n' "$WM_PROCESS_NOTE"
for row in "${WM_TOP_CPU[@]}"; do printf 'CPU\t%s\n' "$row"; done
for row in "${WM_TOP_RAM[@]}"; do printf 'RAM\t%s\n' "$row"; done
for row in "${WM_TOP_IO[@]}"; do printf 'IO\t%s\n' "$row"; done
'''


def collector_source():
    """Test the shipped one-file collector after integration, not a stale copy."""
    runtime = ROOT / "workshop-motd.sh"
    if runtime.is_file():
        text = runtime.read_text()
        start, end = "# BEGIN PROCESS COLLECTOR", "# END PROCESS COLLECTOR"
        if start in text and end in text:
            return text.split(start, 1)[1].split(end, 1)[0]
    return FRAGMENT.read_text()


@contextlib.contextmanager
def collector_file(runtime=None):
    if runtime is not None:
        yield Path(runtime)
        return
    with tempfile.TemporaryDirectory(prefix="motd-collector-code-") as directory:
        path = Path(directory) / "collector.sh"
        path.write_text(collector_source())
        yield path


def invoke(directory=None, prefix="", suffix="", runtime=None, hz=100):
    script = BOOT + '\nsource "$1"\n' + prefix + '\n'
    args = ["bash", "--noprofile", "--norc", "-c", "", "collector-test", "collector.sh"]
    if directory is None:
        script += "wm_collect_processes\n"
    else:
        script += 'wm_collect_processes "$2/proc" "$2/passwd" "$2/ps" "$3"\n'
        args.extend([str(directory), str(hz)])
    script += suffix + "\n" + TAIL
    args[4] = script
    with collector_file(runtime) as source:
        args[6] = str(source)
        start = time.perf_counter()
        result = subprocess.run(args, capture_output=True, text=True, timeout=5)
        elapsed = time.perf_counter() - start
    if result.returncode:
        raise AssertionError(f"Bash exited {result.returncode}: {result.stderr}\n{result.stdout}")
    if result.stderr:
        raise AssertionError(f"Unexpected stderr: {result.stderr}")
    data = {"CPU": [], "RAM": [], "IO": [], "elapsed_seconds": elapsed}
    for line in result.stdout.splitlines():
        kind, _, value = line.partition("\t")
        if kind in ("CPU", "RAM", "IO"):
            data[kind].append(value.split("|"))
        elif kind == "META":
            data["meta"] = dict(zip(("processes", "io_readable", "io_denied", "io_raced", "io_invalid", "partial", "source_ok"), map(int, value.split("\t"))))
        elif kind == "NOTE":
            data["note"] = value
    return data


def stat_record(pid, name="test", start=None):
    if start is None:
        start = BASE_START
    fields = ["S", "1", "1", "1", "0", "-1", "0", "0", "0", "0", "0", "0", "0", "0", "0", "20", "0", "1", "0", str(start), "1048576", "256"]
    return f"{pid} ({name}) {' '.join(fields)}\n"


class ProcessTests(unittest.TestCase):
    def test_fixture_process_with_current_shell_pid_is_not_dropped(self):
        prefix = r'''
mv "$2/proc/2140" "$2/proc/$$"
sed -i "s/^2140 /$$ /" "$2/ps" "$2/proc/$$/stat"
'''
        data = invoke(self.fixture, prefix=prefix)
        self.assertEqual(data['meta']['processes'], 6)
        self.assertEqual(data['IO'][0][5], 'fio')
        self.assertTrue(any(row[3] == 'fio' for row in data['CPU']))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="motd-process-test-")
        self.fixture = Path(self.temp.name) / "fixture"
        shutil.copytree(FIXTURE, self.fixture)

    def tearDown(self):
        self.temp.cleanup()

    def run_collector(self, **kwargs):
        return invoke(self.fixture, **kwargs)

    def test_known_independent_rankings_and_exact_units(self):
        data = self.run_collector()
        self.assertEqual([int(row[0]) for row in data["CPU"]], [2520, 2140, 2261])
        self.assertEqual([int(row[0]) for row in data["RAM"]], [2261, 2457, 2140])
        self.assertEqual([int(row[0]) for row in data["IO"]], [2140, 2510, 2308])
        self.assertEqual(data["CPU"][0][2], "7900")
        self.assertEqual(data["RAM"][0][2], str(8192 * 1024))
        self.assertEqual(data["IO"][0][2:5], [str(180 * 1048576), str(120 * 1048576), str(300 * 1048576)])
        self.assertEqual(data["meta"]["io_readable"], 6)

    def test_permissions_and_real_zero_are_distinct(self):
        if os.geteuid() == 0:
            self.skipTest("Root can bypass the ordinary file permission fixture")
        (self.fixture / "proc/2140/io").chmod(0)
        data = self.run_collector()
        self.assertEqual(data["meta"]["io_denied"], 1)
        self.assertEqual(data["meta"]["io_readable"], 5)
        self.assertNotIn("2140", [r[0] for r in data["IO"]])
        self.assertIn("2140", [r[0] for r in data["CPU"]])

    def test_zero_io_counters_are_valid(self):
        for file in (self.fixture / "proc").glob("*/io"):
            file.write_text("read_bytes: 0\nwrite_bytes: 0\n")
        data = self.run_collector()
        self.assertEqual(data["meta"]["io_readable"], 6)
        self.assertTrue(all(row[2:5] == ["0", "0", "0"] for row in data["IO"]))

    def test_pid_reused_after_ps_uses_fresh_io_name_and_owner(self):
        (self.fixture / "proc/2140/stat").write_text(stat_record(2140, "replacement"))
        (self.fixture / "proc/2140/status").write_text("Uid:\t1001\t1001\t1001\t1001\n")
        data = self.run_collector()
        self.assertEqual(data["IO"][0][1], "technician")
        self.assertEqual(data["IO"][0][-1], "replacement")
        self.assertEqual(data["CPU"][1][-1], "fio")

    def test_pid_reused_during_io_is_rejected(self):
        # Override only the second stat observation to model a changed birth
        # tick. The real reader and the entire production collector still run.
        source = collector_source().replace("wm_proc_stat() {", "wm_proc_stat_real() {", 1)
        replacement = Path(self.temp.name) / "racing.sh"
        replacement.write_text(source + r'''
wm_proc_stat() {
    wm_proc_stat_real "$@" || return
    if [[ $2 == 2140 ]]; then
        WM_TEST_STAT_CALLS=$(( ${WM_TEST_STAT_CALLS:-0} + 1 ))
        (( WM_TEST_STAT_CALLS == 2 )) && WM_STAT_START=$((WM_STAT_START+1))
    fi
    return 0
}
''')
        data = self.run_collector(runtime=replacement)
        self.assertEqual(data["meta"]["io_raced"], 1)
        self.assertNotIn("2140", [r[0] for r in data["IO"]])

    def test_missing_process_is_not_fatal(self):
        shutil.rmtree(self.fixture / "proc/2140")
        data = self.run_collector()
        self.assertEqual(data["meta"]["io_raced"], 1)
        self.assertEqual(data["meta"]["processes"], 5)
        self.assertNotIn("2140", [row[0] for row in data["CPU"]])
        self.assertNotIn("2140", [row[0] for row in data["RAM"]])

    def test_age_is_refreshed_near_later_io_observation(self):
        source = collector_source().replace("wm_proc_stat() {", "wm_proc_stat_real() {", 1)
        replacement = Path(self.temp.name) / "time-advance.sh"
        replacement.write_text(source + r'''
wm_proc_stat() {
    wm_proc_stat_real "$@" || return
    if [[ $2 == 2140 ]]; then
        WM_TEST_STAT_CALLS=$(( ${WM_TEST_STAT_CALLS:-0} + 1 ))
        if (( WM_TEST_STAT_CALLS == 2 )); then
            printf '%s.00 0\n' "''' + str(BASE_UPTIME + 120) + r'''" > "${1%/2140/stat}/uptime"
        fi
    fi
    return 0
}
''')
        data = self.run_collector(runtime=replacement)
        self.assertEqual(int(data["IO"][0][4]), 150 * 1048576)

    def test_short_process_uses_real_fractional_age(self):
        (self.fixture / "proc/2140/stat").write_text(stat_record(2140, "young", BASE_UPTIME * 100 - 50))
        (self.fixture / "proc/2140/io").write_text("read_bytes: 104857600\nwrite_bytes: 52428800\n")
        data = self.run_collector()
        self.assertEqual(data["IO"][0][2:5], [str(200 * 1048576), str(100 * 1048576), str(300 * 1048576)])

    def test_zero_or_future_age_is_unknown(self):
        (self.fixture / "proc/2140/stat").write_text(stat_record(2140, start=BASE_UPTIME * 100))
        (self.fixture / "proc/2510/stat").write_text(stat_record(2510, start=BASE_UPTIME * 100 + 1))
        data = self.run_collector()
        self.assertEqual(data["meta"]["io_invalid"], 2)
        self.assertNotIn("2140", [r[0] for r in data["IO"]])

    def test_unknown_local_uid_keeps_numeric_owner(self):
        file = self.fixture / "passwd"
        file.write_text("root:x:0:0:root:/root:/bin/bash\n")
        data = self.run_collector()
        self.assertEqual(data["CPU"][0][1], "1000")
        self.assertEqual(data["IO"][0][1], "1000")

    def test_missing_status_is_silent_and_keeps_io_owner_unknown(self):
        for file in (self.fixture / "proc").glob("*/status"):
            file.unlink()
        data = self.run_collector()
        self.assertEqual(data["meta"]["io_readable"], 6)
        self.assertTrue(all(row[1] == "?" for row in data["IO"]))
        self.assertEqual(data["CPU"][0][1], "workshop")

    def test_invalid_rss_never_enters_numeric_arithmetic(self):
        file = self.fixture / "ps"
        rows = file.read_text().splitlines()
        for invalid in ("-1", "99999999999999999999", "9223372036854775808", "1+1"):
            with self.subTest(rss=invalid):
                fields = rows[-1].split()
                fields[3] = invalid
                file.write_text("\n".join(rows[:-1] + [" ".join(fields)]) + "\n")
                data = self.run_collector()
                self.assertEqual(data["meta"]["processes"], 5)
                self.assertNotIn(fields[0], [row[0] for row in data["CPU"]])

    def test_parentheses_newlines_controls_and_pipes_are_sanitised(self):
        (self.fixture / "proc/2140/stat").write_text(stat_record(2140, "name ) tricky\n\x1b[31m|bad"))
        data = self.run_collector()
        self.assertEqual(len(data["IO"][0]), 6)
        self.assertNotIn("\x1b", data["IO"][0][-1])
        self.assertIn("name ) tricky", data["IO"][0][-1])

    def test_malformed_or_overflowing_io_is_unknown(self):
        (self.fixture / "proc/2140/io").write_text("read_bytes: 99999999999999999999\nwrite_bytes: 0\n")
        (self.fixture / "proc/2510/io").write_text("read_bytes: -1\nwrite_bytes: 0\n")
        data = self.run_collector()
        self.assertEqual(data["meta"]["io_invalid"], 2)

    def test_near_limit_counter_avoids_multiplication_overflow(self):
        (self.fixture / "proc/2140/io").write_text("read_bytes: 9223372036854775807\nwrite_bytes: 0\n")
        data = self.run_collector()
        self.assertEqual(int(data["IO"][0][2]), 9223372036854775807 // 120)

    def test_clock_ticks_other_than_100(self):
        for file in (self.fixture / "proc").glob("*/stat"):
            pid = int(file.parent.name)
            file.write_text(stat_record(pid, "test", BASE_START * 10))
        data = self.run_collector(hz=1000)
        self.assertEqual(int(data["IO"][0][4]), 300 * 1048576)

    def test_budget_keeps_cpu_ram_complete_and_marks_io_partial(self):
        data = self.run_collector(prefix="BUDGET_CALL_LIMIT=2; BUDGET_CALLS=0")
        self.assertEqual(data["meta"]["partial"], 1)
        self.assertEqual(data["meta"]["processes"], 6)
        self.assertEqual([int(row[0]) for row in data["CPU"]], [2520, 2140, 2261])
        self.assertEqual(data["meta"]["io_readable"], 2)
        self.assertIn("time budget", data["note"])

    def test_missing_ps_is_unknown_and_silent(self):
        (self.fixture / "ps").unlink()
        data = self.run_collector()
        self.assertEqual(data["meta"]["source_ok"], 0)
        self.assertEqual(data["CPU"], [])
        self.assertIn("unavailable", data["note"])

    def test_one_leader_mode(self):
        data = self.run_collector(prefix="TOP_COUNT=1")
        self.assertEqual([len(data[k]) for k in ("CPU", "RAM", "IO")], [1, 1, 1])

    def test_one_two_three_caps_keep_the_true_leaders(self):
        leaders = {'CPU': [2520, 2140, 2261], 'RAM': [2261, 2457, 2140],
                   'IO': [2140, 2510, 2308]}
        for count in (1, 2, 3):
            with self.subTest(count=count):
                data = self.run_collector(prefix=f'TOP_COUNT={count}')
                self.assertEqual(data['meta']['processes'], 6)
                self.assertEqual(data['meta']['io_readable'], 6)
                for metric, expected in leaders.items():
                    self.assertEqual([int(row[0]) for row in data[metric]], expected[:count])

    def test_empty_and_underfilled_tables_keep_only_observed_rows(self):
        file = self.fixture / 'ps'
        rows = file.read_text().splitlines()
        for count in (0, 1, 2, 3):
            with self.subTest(observed=count):
                file.write_text('\n'.join(rows[:count]) + '\n')
                data = self.run_collector()
                self.assertEqual(data['meta']['processes'], count)
                self.assertEqual(data['meta']['io_readable'], count)
                for metric in ('CPU', 'RAM', 'IO'):
                    self.assertEqual(len(data[metric]), count)

    def test_ties_keep_lowest_pids_independent_of_observation_order(self):
        rows = (self.fixture / 'ps').read_text().splitlines()
        tied = [' '.join((row.split()[0], '1000', '0.0', '1024', '120', 'tie'))
                for row in reversed(rows)]
        (self.fixture / 'ps').write_text('\n'.join(tied) + '\n')
        for path in (self.fixture / 'proc').glob('*/io'):
            path.write_text('read_bytes: 0\nwrite_bytes: 0\n')
        data = self.run_collector()
        for metric in ('CPU', 'RAM', 'IO'):
            self.assertEqual([int(row[0]) for row in data[metric]], [2140, 2261, 2308])

    def test_late_cpu_ram_io_leader_is_not_skipped_by_small_cap(self):
        rows = (self.fixture / 'ps').read_text().splitlines()
        rows[-1] = '2520 1000 999.9 99999999 120 late-leader'
        (self.fixture / 'ps').write_text('\n'.join(rows) + '\n')
        (self.fixture / 'proc/2520/io').write_text('read_bytes: 125829120000\nwrite_bytes: 0\n')
        data = self.run_collector(prefix='TOP_COUNT=1')
        for metric in ('CPU', 'RAM', 'IO'):
            self.assertEqual(data[metric][0][0], '2520')

    def test_disabled_cpu_and_ram_skip_their_ranking(self):
        data = self.run_collector(prefix='SHOW_TOP_CPU=false; SHOW_TOP_RAM=false')
        self.assertEqual(data['CPU'], [])
        self.assertEqual(data['RAM'], [])
        self.assertEqual([int(row[0]) for row in data['IO']], [2140, 2510, 2308])

    def test_each_feature_combination_only_collects_enabled_metrics(self):
        expected = {'CPU': [2520, 2140, 2261], 'RAM': [2261, 2457, 2140],
                    'IO': [2140, 2510, 2308]}
        for mask in range(8):
            with self.subTest(mask=mask):
                enabled = {metric: bool(mask & (1 << index))
                           for index, metric in enumerate(expected)}
                prefix = '; '.join(f'SHOW_TOP_{metric}={str(value).lower()}'
                                   for metric, value in enabled.items())
                data = self.run_collector(prefix=prefix)
                for metric, leaders in expected.items():
                    self.assertEqual([int(row[0]) for row in data[metric]],
                                     leaders if enabled[metric] else [])
                self.assertEqual(data['meta']['io_readable'], 6 if enabled['IO'] else 0)

    def test_unreadable_io_does_not_read_stat_or_status(self):
        if os.geteuid() == 0:
            self.skipTest('Root can bypass the ordinary file permission fixture')
        for path in (self.fixture / 'proc').glob('*/io'):
            path.chmod(0)
        prefix = 'wm_proc_stat() { printf "unexpected stat read" >&2; return 1; }'
        data = self.run_collector(prefix=prefix)
        self.assertEqual(data['meta']['io_denied'], 6)
        self.assertEqual(data['IO'], [])
        self.assertEqual(len(data['CPU']), 3)

    def test_disabled_io_does_not_read_counters_or_launch_getconf(self):
        prefix = r'''
SHOW_TOP_IO=false; WM_TEST_RUNS=0; WM_TEST_STAT_CALLS=0
wm_run() { WM_TEST_RUNS=$((WM_TEST_RUNS+1)); return 17; }
wm_proc_stat() { WM_TEST_STAT_CALLS=$((WM_TEST_STAT_CALLS+1)); return 17; }
'''
        data = self.run_collector(prefix=prefix, suffix='(( WM_TEST_RUNS == 0 && WM_TEST_STAT_CALLS == 0 )) || exit 97', hz="")
        self.assertEqual(len(data["CPU"]), 3)
        self.assertEqual(len(data["RAM"]), 3)
        self.assertEqual(data["IO"], [])


@contextlib.contextmanager
def live_loads():
    """Bounded live loads. Caller must remain alive to preserve processes."""
    children = []
    # This workspace is disk-backed; /tmp may be tmpfs, whose writes correctly
    # have zero storage-layer write_bytes and cannot validate disk accounting.
    with tempfile.TemporaryDirectory(prefix=".motd-live-load-", dir=ROOT) as directory:
        path = Path(directory)
        # CPU and memory are one controlled process with a 20-second maximum.
        code = """import ctypes,os,sys,time
ctypes.CDLL(None).prctl(15,b'motd-cpu-test',0,0,0)
buf=bytearray(16*1024*1024)
for i in range(0,len(buf),4096): buf[i]=1
print(os.getpid(),flush=True)
end=time.monotonic()+20
x=1
while time.monotonic()<end: x=(x*1664525+1013904223)&0xffffffff
"""
        children.append(subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True))
        cpu_pid = int(children[-1].stdout.readline())
        # A single 16 MiB regular-file write, then hold so cumulative counters
        # remain visible. Its declining lifetime average is deliberately honest.
        code = """import ctypes,os,sys,time
ctypes.CDLL(None).prctl(15,b'motd-write-test',0,0,0)
with open(sys.argv[1],'wb',buffering=0) as f:
 block=b'x'*(1024*1024)
 for _ in range(16): f.write(block)
 os.fsync(f.fileno())
print(os.getpid(),flush=True)
time.sleep(20)
"""
        children.append(subprocess.Popen([sys.executable, "-c", code, str(path / "scratch.bin")], stdout=subprocess.PIPE, text=True))
        write_pid = int(children[-1].stdout.readline())
        try:
            yield {"cpu_pid": cpu_pid, "write_pid": write_pid, "scratch_bytes": 16 * 1024 * 1024, "resident_allocation_bytes": 16 * 1024 * 1024, "scratch_path": str(path / "scratch.bin")}
        finally:
            for child in children:
                if child.poll() is None:
                    child.terminate()
            for child in children:
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def live_check():
    with live_loads() as info:
        time.sleep(0.5)  # test workload preparation, never production sampling
        io_fields = dict(line.split(":", 1) for line in Path(f'/proc/{info["write_pid"]}/io').read_text().splitlines())
        raw_write_bytes = int(io_fields["write_bytes"])
        stat_fields = Path(f'/proc/{info["write_pid"]}/stat').read_text().rsplit(") ", 1)[1].split()
        start_ticks = int(stat_fields[19])
        hz = os.sysconf("SC_CLK_TCK")
        def uptime_cs():
            value = Path('/proc/uptime').read_text().split()[0]
            whole, fraction = value.split('.')
            return int(whole) * 100 + int((fraction + '00')[:2])
        start_cs = (start_ticks // hz) * 100 + (start_ticks % hz) * 100 // hz
        before_cs = uptime_cs()
        data = invoke(prefix="TOP_COUNT=10")
        after_cs = uptime_cs()
        cpu = next((r for r in data["CPU"] if int(r[0]) == info["cpu_pid"]), None)
        ram = next((r for r in data["RAM"] if int(r[0]) == info["cpu_pid"]), None)
        io = next((r for r in data["IO"] if int(r[0]) == info["write_pid"]), None)
        checks = {
            "cpu_child_observed": cpu is not None,
            "cpu_percent_plausible": cpu is not None and 300 <= int(cpu[2]) <= 1100,
            "resident_allocation_visible": ram is not None and int(ram[2]) >= 16 * 1024,
            "write_child_observed": io is not None,
            "write_counter_nonzero": io is not None and int(io[3]) > 0,
            "combined_rate_is_sum": io is not None and int(io[4]) == int(io[2]) + int(io[3]),
            "write_rate_matches_counter_and_lifetime": io is not None and raw_write_bytes * 100 // (after_cs - start_cs) <= int(io[3]) <= raw_write_bytes * 100 // (before_cs - start_cs),
            "scratch_size_bounded": Path(info["scratch_path"]).stat().st_size == 16 * 1024 * 1024,
        }
        report = {"test": "Real Linux /proc smoke; same-user bounded children", "checks": checks,
                  "passed": all(checks.values()), "cpu_percent": int(cpu[2]) / 10 if cpu else None,
                  "rss_KiB": int(ram[2]) if ram else None, "io_row_Bps": io,
                  "collector_wall_seconds_including_bash_start": data["elapsed_seconds"],
                  "scratch_bytes": info["scratch_bytes"], "euid": os.geteuid(),
                  "raw_kernel_write_bytes": raw_write_bytes,
                  "writer_age_bound_centiseconds": [before_cs - start_cs, after_cs - start_cs],
                  "scratch_filesystem": subprocess.run(["stat", "-f", "-c", "%T", str(ROOT)], capture_output=True, text=True, check=True).stdout.strip(),
                  "test_correction": "Initial scratch path was tmpfs and correctly produced zero storage write_bytes; validation moved to a bounded regular file on the workspace filesystem.",
                  "limitations": ["Ordinary same-user workload; no cross-UID privileged collection claim.", "Lifetime-average CPU and I/O, not a recent interval rate.", "The test's 0.5-second workload warmup is outside production runtime."]}
    report["scratch_cleaned"] = not Path(info["scratch_path"]).exists()
    report["children_cleaned"] = not Path(f'/proc/{info["cpu_pid"]}').exists() and not Path(f'/proc/{info["write_pid"]}').exists()
    return report


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--live-load":
        seconds = min(18, max(1, float(sys.argv[2]) if len(sys.argv) > 2 else 15))
        with live_loads() as data:
            print(json.dumps(data), flush=True)
            time.sleep(seconds)
    elif len(sys.argv) == 2 and sys.argv[1] == "--live-check":
        report = live_check()
        report["collector_source_sha256"] = hashlib.sha256(collector_source().encode()).hexdigest()
        target = ROOT / "evidence/processes-live.json"
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
        raise SystemExit(not report["passed"])
    else:
        unittest.main(verbosity=2)
