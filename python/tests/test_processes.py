"""Behavioral process-collector tests; no host mutations or sampled sleeps."""
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("motd_process_tests", ROOT / "workshop-motd.py")
MOTD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOTD)
FIXTURE = ROOT / "tests" / "fixtures" / "workshop"
if not FIXTURE.exists():
    FIXTURE = ROOT.parent / "standalone" / "tests" / "fixtures" / "workshop"


class Context:
    def __init__(self, root, top=3, **settings):
        self.fixture = str(root)
        self.proc = str(root / "proc")
        self.passwd = str(root / "passwd")
        self.cfg = dict(TOP_COUNT=top, SHOW_TOP_CPU=True, SHOW_TOP_RAM=True,
                        SHOW_TOP_IO=True, PROCESS_BUDGET_MS=0)
        self.cfg.update(settings)
        self.data = {}
        self.deadline = time.monotonic() + 2
        self.exhausted = False
        self.diagnostics = []

    def read(self, path, limit=1048576):
        try:
            with open(path, encoding="utf-8", errors="replace") as stream:
                return stream.read(limit)
        except OSError:
            return ""

    def warn(self, text):
        self.diagnostics.append(text)


def write_process(root, pid, *, ticks=100, rss=100, read_bytes=0,
                  write_bytes=0, start=10000, name="task", uid=1000):
    directory = root / "proc" / str(pid)
    directory.mkdir(parents=True, exist_ok=True)
    fields = ["0"] * 52
    fields[0] = "S"
    fields[11] = str(ticks)
    fields[12] = "0"
    fields[19] = str(start)
    fields[21] = str(rss)
    (directory / "stat").write_bytes((str(pid) + " (" + name + ") " + " ".join(fields)).encode())
    (directory / "io").write_text("read_bytes: %d\nwrite_bytes: %d\n" % (read_bytes, write_bytes))
    (directory / "status").write_text("Name:\ttask\nUid:\t%d\t%d\t%d\t%d\n" % (uid, uid, uid, uid))
    return directory


class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="motd-process-test-")
        self.root = Path(self.temp.name)
        (self.root / "proc").mkdir()
        (self.root / "proc" / "uptime").write_text("200.00 100.00\n")
        (self.root / "passwd").write_text("worker:x:1000:1000:Worker:/tmp:/bin/bash\n")

    def tearDown(self):
        self.temp.cleanup()

    def collect(self, top=3, **settings):
        ctx = Context(self.root, top, **settings)
        MOTD.collect_processes(ctx)
        return ctx

    def test_canonical_workshop_values_and_coverage(self):
        ctx = Context(FIXTURE)
        MOTD.collect_processes(ctx)
        self.assertEqual([(x[0], x[2]) for x in ctx.data["TOP_CPU"]],
                         [("2520", 7900), ("2140", 2450), ("2261", 950)])
        self.assertEqual([(x[0], x[2]) for x in ctx.data["TOP_RAM"]],
                         [("2261", 8388608), ("2457", 6291456), ("2140", 1048576)])
        self.assertEqual([(x[0], x[2], x[3], x[4]) for x in ctx.data["TOP_IO"]],
                         [("2140", 188743680, 125829120, 314572800),
                          ("2510", 0, 157286400, 157286400),
                          ("2308", 99614720, 0, 99614720)])
        self.assertEqual(ctx.data["PROCESS_NOTE"], "CPU/I/O: lifetime avg; I/O coverage 6/6")

    def test_adaptive_counts_one_two_three_and_larger_cap(self):
        for population in (0, 1, 2, 3, 7):
            with self.subTest(population=population):
                for directory in (self.root / "proc").iterdir():
                    if directory.is_dir():
                        shutil.rmtree(directory)
                for i in range(population):
                    write_process(self.root, 10 + i)
                for cap in (1, 2, 3, 100):
                    result = self.collect(cap).data
                    for key in ("TOP_CPU", "TOP_RAM", "TOP_IO"):
                        self.assertEqual(len(result[key]), min(cap, population))

    def test_ties_use_ascending_pid_not_creation_order(self):
        for pid in (91, 7, 42, 23):
            write_process(self.root, pid)
        result = self.collect().data
        for key in ("TOP_CPU", "TOP_RAM", "TOP_IO"):
            self.assertEqual([x[0] for x in result[key]], ["7", "23", "42"])

    def test_top_one_uses_same_winner_as_top_three(self):
        for pid in range(30, 2, -1):
            write_process(self.root, pid, ticks=pid, rss=31-pid,
                          read_bytes=pid * 100, write_bytes=pid * 200)
        one, three = self.collect(1).data, self.collect(3).data
        for key in ("TOP_CPU", "TOP_RAM", "TOP_IO"):
            self.assertEqual(one[key], three[key][:1])

    def test_zero_io_is_a_readable_observation(self):
        write_process(self.root, 10)
        result = self.collect().data
        self.assertEqual(result["TOP_IO"][0][2:5], (0, 0, 0))
        self.assertEqual(result["IO_READABLE"], 1)

    def test_io_ranks_sum_and_preserves_both_directions(self):
        write_process(self.root, 10, read_bytes=2000, write_bytes=0)
        write_process(self.root, 11, read_bytes=1200, write_bytes=1200)
        self.assertEqual(self.collect(1).data["TOP_IO"][0][0:5],
                         ("11", "worker", 12, 12, 24))

    def test_cpu_above_one_logical_cpu_is_not_clamped(self):
        write_process(self.root, 10, ticks=25000)
        self.assertEqual(self.collect().data["TOP_CPU"][0][2], 2500)

    def test_names_cannot_inject_controls_or_break_stat_parser(self):
        write_process(self.root, 10, name="bad) name\n\x1b[31m|é")
        data = self.collect().data
        for key in ("TOP_CPU", "TOP_RAM", "TOP_IO"):
            name = data[key][0][-1]
            self.assertNotIn("\x1b", name)
            self.assertNotIn("\n", name)
            self.assertNotIn("|", name)
            self.assertTrue(name.isascii())

    def test_process_age_zero_or_future_is_unknown_not_zero_cpu(self):
        for start in (20000, 20001):
            write_process(self.root, 10, start=start)
            data = self.collect().data
            self.assertEqual(data["TOP_CPU"], [])
            self.assertEqual(data["TOP_IO"], [])
            self.assertEqual(len(data["TOP_RAM"]), 1)
            self.assertEqual(data["IO_INVALID"], 1)

    def test_malformed_negative_stat_does_not_become_large_unsigned_value(self):
        write_process(self.root, 10, ticks=-1)
        data = self.collect().data
        self.assertEqual(data["TOP_CPU"], [])
        self.assertEqual(data["PROCESS_STATS"]["stat_invalid"], 1)

    def test_uint64_and_subsecond_age_use_integer_arithmetic(self):
        write_process(self.root, 10, start=19999, read_bytes=18446744073709551615)
        data = self.collect().data
        self.assertEqual(data["TOP_IO"][0][2], 1844674407370955161500)

    def test_malformed_io_does_not_damage_cpu_or_ram(self):
        directory = write_process(self.root, 10)
        for raw in ("read_bytes: -1\nwrite_bytes: 1\n",
                    "read_bytes: 1\n", "read_bytes: 1\nread_bytes: 2\nwrite_bytes: 1\n",
                    "read_bytes: 18446744073709551616\nwrite_bytes: 0\n"):
            (directory / "io").write_text(raw)
            data = self.collect().data
            self.assertEqual(data["TOP_IO"], [])
            self.assertEqual(len(data["TOP_CPU"]), 1)
            self.assertEqual(len(data["TOP_RAM"]), 1)
            self.assertEqual(data["IO_INVALID"], 1)

    def test_permission_denial_stays_distinct_from_zero(self):
        write_process(self.root, 10)
        original = MOTD._proc_read_at
        def denied(directory, name, limit=4096):
            if name == "io":
                raise PermissionError(13, "fixture denied")
            return original(directory, name, limit)
        with mock.patch.object(MOTD, "_proc_read_at", denied):
            data = self.collect().data
        self.assertEqual(data["IO_DENIED"], 1)
        self.assertEqual(data["TOP_IO"], [])
        self.assertIn("1 unreadable", data["PROCESS_NOTE"])

    def test_denied_stat_does_not_claim_complete_leader_observation(self):
        write_process(self.root, 10)
        original = MOTD._proc_read_at
        def denied(directory, name, limit=4096):
            if name == "stat":
                raise PermissionError(13, "fixture denied")
            return original(directory, name, limit)
        with mock.patch.object(MOTD, "_proc_read_at", denied):
            data = self.collect().data
        self.assertEqual(data["PROC_PARTIAL"], 1)
        self.assertEqual(data["PROCESS_STATS"]["enumerated"], 1)
        self.assertIn("1 unreadable process records", data["PROCESS_NOTE"])
        self.assertNotIn("time budget reached", data["PROCESS_NOTE"])

    @unittest.skipIf(os.geteuid() == 0, "root can bypass a fixture's file mode")
    def test_real_filesystem_permission_denial(self):
        directory = write_process(self.root, 10)
        path = directory / "io"
        path.chmod(0)
        try:
            data = self.collect().data
        finally:
            path.chmod(0o600)
        self.assertEqual(data["IO_DENIED"], 1)
        self.assertEqual(data["TOP_IO"], [])

    def test_reused_pid_cannot_acquire_new_owner(self):
        directory = write_process(self.root, 10, uid=1000)
        original = MOTD._proc_read_at
        swapped = []
        def swap_after_io(fd, name, limit=4096):
            raw = original(fd, name, limit)
            if name == "io" and not swapped:
                directory.rename(self.root / "old-process")
                write_process(self.root, 10, start=10001, uid=1234)
                swapped.append(True)
            return raw
        with mock.patch.object(MOTD, "_proc_read_at", swap_after_io):
            data = self.collect().data
        self.assertEqual(data["TOP_CPU"][0][1], "?")
        self.assertEqual(data["TOP_IO"][0][1], "?")
        self.assertEqual(data["PROCESS_STATS"]["owner_unknown"], 1)

    def test_owner_reads_are_limited_to_distinct_retained_winners(self):
        for pid in range(10, 110):
            write_process(self.root, pid, ticks=pid * 100, rss=pid, read_bytes=pid * 100)
        original = MOTD._proc_owner
        with mock.patch.object(MOTD, "_proc_owner", wraps=original) as lookup:
            self.collect(3)
        self.assertLessEqual(lookup.call_count, 9)
        self.assertEqual(lookup.call_count, 3)

    def test_numeric_owner_without_passwd_entry(self):
        write_process(self.root, 10, uid=123456)
        self.assertEqual(self.collect().data["TOP_CPU"][0][1], "123456")

    def test_invalid_passwd_uids_do_not_discard_valid_records(self):
        write_process(self.root, 10)
        (self.root / "passwd").write_text(
            "superscript:x:²:1:Bad:/tmp:/bin/sh\n"
            "nonascii:x:١٠٠٠:1:Bad:/tmp:/bin/sh\n"
            "oversized:x:" + "9" * 10000 + ":1:Bad:/tmp:/bin/sh\n"
            "over32bits:x:4294967296:1:Bad:/tmp:/bin/sh\n"
            ":x:1000:1:Bad:/tmp:/bin/sh\n"
            "worker:x:1000:1000:Worker:/tmp:/bin/bash\n")
        data = self.collect().data
        for key in ("TOP_CPU", "TOP_RAM", "TOP_IO"):
            self.assertEqual(data[key][0][1], "worker")

    def test_preexpired_deadline_labels_partial_data(self):
        write_process(self.root, 10)
        ctx = Context(self.root)
        ctx.deadline = time.monotonic() - 1
        MOTD.collect_processes(ctx)
        self.assertEqual(ctx.data["TOP_CPU"], [])
        self.assertEqual(ctx.data["PROC_PARTIAL"], 1)
        self.assertIn("time budget reached", ctx.data["PROCESS_NOTE"])

    def test_owner_deadline_distinguishes_total_and_process_allowances(self):
        write_process(self.root, 10)
        cases = ((0, [9.0, 11.0], True),
                 (1000, [1.0, 1.5, 3.0], False))
        for process_ms, clock_values, exhausted in cases:
            with self.subTest(process_ms=process_ms):
                ctx = Context(self.root, PROCESS_BUDGET_MS=process_ms)
                ctx.deadline = 10.0
                with mock.patch.object(MOTD.time, "monotonic", side_effect=clock_values):
                    MOTD.collect_processes(ctx)
                self.assertEqual(ctx.data["PROC_PARTIAL"], 1)
                self.assertEqual(ctx.data["PROCESS_STATS"]["timed_out"], 1)
                self.assertEqual(ctx.data["PROCESS_STATS"]["owner_unknown"], 1)
                self.assertEqual(ctx.exhausted, exhausted)

    def test_timeout_disabled_scans_population(self):
        write_process(self.root, 10)
        ctx = Context(self.root)
        ctx.deadline = 0
        MOTD.collect_processes(ctx)
        self.assertEqual(ctx.data["PROC_COUNT"], 1)
        self.assertEqual(ctx.data["PROC_PARTIAL"], 0)

    def test_disabled_io_does_not_open_io(self):
        write_process(self.root, 10)
        original = MOTD._proc_read_at
        def no_io(directory, name, limit=4096):
            self.assertNotEqual(name, "io")
            return original(directory, name, limit)
        with mock.patch.object(MOTD, "_proc_read_at", no_io):
            data = self.collect(SHOW_TOP_IO=False).data
        self.assertEqual(data["TOP_IO"], [])
        self.assertEqual(len(data["TOP_CPU"]), 1)

    def test_all_process_metrics_disabled_do_no_proc_work(self):
        with mock.patch.object(MOTD.os, "scandir", side_effect=AssertionError("unneeded scan")):
            data = self.collect(SHOW_TOP_IO=False, SHOW_TOP_CPU=False, SHOW_TOP_RAM=False).data
        self.assertEqual(data["PROCESS_NOTE"], "disabled")

    def test_proc_root_unavailable_is_not_empty_healthy_snapshot(self):
        shutil.rmtree(self.root / "proc")
        ctx = self.collect()
        self.assertEqual(ctx.data["PROCESS_NOTE"], "Process snapshot unavailable")
        self.assertTrue(ctx.diagnostics)

    def test_oversized_uptime_is_rejected_before_big_integer_conversion(self):
        write_process(self.root, 10)
        # Below CPython's configurable integer-string limit: this specifically
        # exercises our proc-field validation, not the interpreter's backstop.
        (self.root / "proc" / "uptime").write_text("9" * 100 + ".00\n")
        ctx = self.collect()
        self.assertEqual(ctx.data["PROCESS_NOTE"], "Process snapshot unavailable")
        self.assertTrue(ctx.diagnostics)


if __name__ == "__main__":
    unittest.main()
