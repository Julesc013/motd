#!/usr/bin/env python3
"""Compare two trusted Workshop MOTD sources using serial real-PTY runs.

Development tooling only. Reuses benchmark.py for bounded fixture generation,
PTY capture and resource accounting; never installs or changes login hooks.
The default compares complete releases. --scope collector substitutes only the
candidate process collector into the baseline to isolate that optimization.
"""
import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import statistics
import tempfile

import benchmark as bench


ROOT = Path(__file__).resolve().parents[1]
BEGIN = "# BEGIN PROCESS COLLECTOR"
END = "# END PROCESS COLLECTOR"


def digest(source):
    return hashlib.sha256(source).hexdigest()


def collector(source):
    if source.count(BEGIN) != 1 or source.count(END) != 1:
        raise ValueError("Expected exactly one marked process collector")
    before, body = source.split(BEGIN, 1)
    fragment, after = body.split(END, 1)
    return before, fragment, after


def with_top_count(source, count):
    """Use the same literal setting on RC1, whose CLI lacks --top, and RC2."""
    matches = list(re.finditer(r"(?m)^TOP_COUNT=[0-9]+(?=[ \t]*(?:#|$))", source))
    if len(matches) != 1:
        raise ValueError("Expected exactly one literal top-level TOP_COUNT setting")
    match = matches[0]
    return source[:match.start()] + f"TOP_COUNT={count}" + source[match.end():]


def markdown(report):
    lines = ["# Workshop MOTD release comparison", "",
             f"Measured at {report['created_utc']}.", "",
             f"Scope: **{report['scope']}**. {report['method']}", "",
             "The samples were collected in the execution environment below, not on the Interactive workshop machine. Small differences may be scheduling noise; this is an observed comparison, not a latency guarantee.", "",
             "## Input sources", "", "| Source | SHA-256 |", "|---|---|",
             f"| Baseline | `{report['baseline_sha256']}` |",
             f"| Candidate | `{report['candidate_sha256']}` |",
             f"| Compared candidate | `{report['compared_candidate_sha256']}` |", "",
             "The JSON also records every executed source hash after setting its process-table limit. Complete input files must remain unchanged for the duration of the comparison.", "",
             "## Paired results", "",
             "| Processes | Limit | Pairs | Baseline median ms | Candidate median ms | Paired median saved ms |",
             "|---|---:|---:|---:|---:|---:|"]
    for item in report["results"]:
        baseline = item["series"]["baseline"]["summary"]
        candidate = item["series"]["candidate"]["summary"]
        lines.append(f"| {item['processes']} | {item['top_count']} | {item['pairs']} | {baseline['median_ms']:.3f} | {candidate['median_ms']:.3f} | {item['median_paired_saved_ms']:.3f} |")
    lines += ["", "A positive paired saving means the candidate completed sooner. The median of paired differences need not equal the difference of the two medians.", "",
              "## Interpretation limits", ""]
    lines += [f"- {item}" for item in report["limitations"]]
    lines += ["", "## Environment", "", "| Field | Recorded value |", "|---|---|"]
    lines += [f"| {key} | {value} |" for key, value in report["environment"].items()]
    lines += ["", "## Reproduce", "",
              "Run from standalone/ with trusted baseline and candidate files. Check their hashes against the input hashes above. Timing will vary with the host and its load.", "", "```bash",
              report["reproduce"], "```", "",
              "Neither this tool nor Python is installed by the standalone runtime.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "workshop-motd.sh")
    parser.add_argument("--scope", choices=("whole", "collector"), default="whole")
    parser.add_argument("--top-counts", nargs="+", type=int, default=[1, 2, 3])
    parser.add_argument("--live-pairs", type=int, default=12)
    parser.add_argument("--fixture-pairs", type=int, default=4)
    parser.add_argument("--scale", nargs="*", type=int, default=[])
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc2-release-comparison.json")
    args = parser.parse_args()
    if not all(1 <= n <= 10 for n in args.top_counts) or len(set(args.top_counts)) != len(args.top_counts):
        parser.error("--top-counts must be distinct values from 1 to 10")
    if not 1 <= args.live_pairs <= 100 or not 1 <= args.fixture_pairs <= 100:
        parser.error("Pair counts must be 1..100")
    if any(not 1 <= n <= 10000 for n in args.scale):
        parser.error("Scale fixtures must contain 1..10000 processes")
    baseline_bytes = args.baseline.read_bytes()
    candidate_bytes = args.candidate.read_bytes()
    baseline, candidate = baseline_bytes.decode(), candidate_bytes.decode()
    compared_candidate = candidate
    if args.scope == "collector":
        before, _, after = collector(baseline)
        _, fragment, _ = collector(candidate)
        compared_candidate = before + BEGIN + fragment + END + after
    command_example = ("python3 tools/compare_releases.py --baseline /path/to/rc1.sh "
                       f"--candidate workshop-motd.sh --scope {args.scope} "
                       f"--top-counts {' '.join(map(str, args.top_counts))} "
                       f"--live-pairs {args.live_pairs} --fixture-pairs {args.fixture_pairs}")
    if args.scale:
        command_example += " --scale " + " ".join(map(str, args.scale))
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": args.scope,
        "method": "Serial paired real-PTY invocations, with baseline/candidate order alternating and process-table limits interleaved in rotating order. No cache dropping or sampling sleeps.",
        "baseline_sha256": digest(baseline_bytes), "candidate_sha256": digest(candidate_bytes),
        "compared_candidate_sha256": digest(compared_candidate.encode()),
        "harness_sha256": digest(Path(__file__).read_bytes()),
        "benchmark_helpers_sha256": digest(Path(bench.__file__).read_bytes()),
        "environment": bench.environment(), "executed_sources": {}, "results": [],
        "reproduce": command_example,
        "limitations": [
            "Wall time includes process launch, collection, output and PTY drain; it excludes SSH authentication, network latency and client drawing.",
            "A smaller table limit still examines every captured process. It reduces ranking and formatting work, not the number of candidate PIDs.",
            "Large scenarios are synthetic files, not thousands of live tasks. RSS increases in scan order, so every process becomes a RAM leader; this deliberately exercises insertion work.",
            "CPU/RAM finish from captured ps data after the I/O budget expires. Large lists may exceed the cooperative overall budget; it is not a hard wall-clock limit.",
            "I/O leaders are only among readable, collected counters when coverage is partial; zero and unavailable observations remain distinct.",
            "Repeated runs are warm observations without a cold-cache guarantee. Raw paired samples and coverage for every run are retained in the JSON.",
        ],
    }
    with tempfile.TemporaryDirectory(prefix="motd-release-compare-") as directory:
        sources = {}
        for variant, source in (("baseline", baseline), ("candidate", compared_candidate)):
            for count in args.top_counts:
                text = with_top_count(source, count)
                path = Path(directory) / f"{variant}-top{count}.sh"
                path.write_text(text)
                sources[variant, count] = path
                report["executed_sources"][f"{variant}_top{count}"] = digest(text.encode())
        for size, repeats in [("live", args.live_pairs)] + [(n, args.fixture_pairs) for n in args.scale]:
            fixture_context = contextlib.nullcontext((None, 0)) if size == "live" else bench.scale_fixture(size)
            with fixture_context as (fixture, fixture_bytes):
                series = {count: {variant: [] for variant in ("baseline", "candidate")} for count in args.top_counts}
                for iteration in range(repeats):
                    shift = iteration % len(args.top_counts)
                    order = args.top_counts[shift:] + args.top_counts[:shift]
                    for count in order:
                        variants = ("baseline", "candidate") if iteration % 2 == 0 else ("candidate", "baseline")
                        for variant in variants:
                            command = ["bash", "--noprofile", "--norc", str(sources[variant, count]), "--show", "--width", "80"]
                            if fixture:
                                command += ["--fixture", str(fixture)]
                            row, output, errors = bench.capture(command)
                            if row["exit_code"] or row["timed_out"] or errors or not output.strip():
                                raise RuntimeError(f"Comparison failed: {variant}, limit {count}: {row}; stderr={errors!r}")
                            row["coverage"] = bench.coverage_observation(bench.ANSI.sub(b"", output).decode(errors="replace"))
                            series[count][variant].append(row)
                for count in args.top_counts:
                    samples = series[count]
                    saved = [old["wall_ms"] - new["wall_ms"] for old, new in zip(samples["baseline"], samples["candidate"])]
                    item = {"processes": size, "top_count": count, "pairs": repeats,
                            "fixture_bytes": fixture_bytes,
                            "series": {variant: {"summary": bench.summary(rows), "raw_runs": rows}
                                       for variant, rows in samples.items()},
                            "paired_saved_ms": saved, "median_paired_saved_ms": statistics.median(saved)}
                    report["results"].append(item)
                    print(json.dumps({"processes": size, "limit": count,
                                      "baseline_median_ms": item["series"]["baseline"]["summary"]["median_ms"],
                                      "candidate_median_ms": item["series"]["candidate"]["summary"]["median_ms"],
                                      "median_paired_saved_ms": item["median_paired_saved_ms"]}), flush=True)
    if args.baseline.read_bytes() != baseline_bytes or args.candidate.read_bytes() != candidate_bytes:
        raise RuntimeError("An input source changed during the comparison; rerun after sources are fixed")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    args.output.with_suffix(".md").write_text(markdown(report))


if __name__ == "__main__":
    main()
