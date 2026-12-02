# Conditional V5 premortem: a C implementation

**Status:** contingency analysis, not a committed rewrite or release plan.  
**Prepared:** 2026-12-03 AEDT.  
**Current product:** V4 remains the supported Python implementation for Interactive. No C MOTD runtime was implemented for this release.

This document assumes a future C rewrite failed, then asks which decisions would
have caused that failure. The failure scenarios are hypothetical. Current
measurements and their limitations belong in [BENCHMARKS.md](BENCHMARKS.md), not
in projected C performance numbers. The supplied earlier C/Python scanners are
research prototypes: they did not implement the complete dashboard, providers,
installer, configuration, session handling and failure behaviour. Their timings
cannot establish the speedup of a feature-complete V5.

## 1. We rewrote a program that was already fast enough

The first failure would be spending maintenance effort on a language change
without improving the workshop's actual login experience. Keep Python while it
meets the operational requirement. The targets remain under 50 ms where practical,
under 100 ms preferred, and 400 ms as the design bound; the default cooperative
collection allowance is 2,000 ms. These are different quantities: increasing the
allowance prevents premature abandonment but does not make a slow login fast.

Reconsider C only after repeated measurements on the actual workshop hardware
show an unacceptable delay under representative process populations, disk work
and concurrent logins. Record full invocation time, stage time, completeness,
process visibility, interpreter/build versions, percentile tails and maximum
observed time. Measure the SSH path too, while separating authentication and
connection establishment from the MOTD contribution. A fast collector is not
proof of a fast login, and a slow SSH connection is not proof of a slow collector.

Before a rewrite, identify the dominant stage and try the corresponding small
Python change. Examples include eliminating an unnecessary provider invocation,
reducing repeated parsing, indexing sessions, or disabling an expensive optional
detail through documented company policy. Preserve the requested information;
quietly skipping work to win a benchmark is a regression. A representative
native prototype must then show a material end-to-end benefit that justifies
another compiler, architecture matrix and memory-safety burden.

Amdahl's relationship gives the constraint:

$$
S_{overall}=\frac{1}{(1-f)+f/s}
$$

Here, `f` is the measured fraction of elapsed time that the proposed change
accelerates, and `s` is its speedup. This is a model, not a C forecast. Interpreter
startup can disappear, but provider startup, scheduler contention, procfs work,
permissions and terminal delivery remain. Replacing Python arithmetic cannot
eliminate a slow `systemctl` request. Replace a provider only when its measured
cost warrants the added interface and parsing responsibility.

## 2. We expected a language change to remove the scan

An exact maximum over unexamined process scores requires examining every visible
candidate: an unread process could be the winner. Therefore `--top 1` does not
make the collector constant-time. It reduces retained state and selection work.
Without an already-maintained index, collection has an `Omega(N)` information
requirement for `N` visible processes. A persistent index would introduce a daemon,
freshness policy and installation complexity; it is outside this product's
current constraints.

The existing bounded insertion lists cost `O(N*K)` in the worst case and retain
`O(K)` process records per metric. For the default `K=3`, that is effectively
linear in population. A heap can reduce selection to `O(N log K)` for larger K,
but its additional machinery must earn its place in measurements. C changes
constant costs, not the requirement to read candidate metrics.

Session merging is another algorithmic opportunity. The current conservative
merge can compare `W` who records with `L` logind records: `O(W*L)`. If sessions
become the bottleneck, first improve the Python implementation with explicit
indexes and one-to-one queues for terminal identity and validated fallback keys.
Do not collapse sessions merely because a user and address match. Preserve
multiplicity, missing TTYs, date/year distinctions and graphical seats. Indexing
can reduce usual lookup work without changing languages; ambiguous collisions
still need careful handling. Rendering every session also has an unavoidable
cost proportional to the output size. A process limit must never cap sessions.

## 3. We confused an old C standard with a portable executable

A reasonable provisional source baseline is **C99**, subject to the real target
inventory. Its integer facilities and declaration rules support clearer code
than forcing C89-compatible substitutes. There is no reason to adopt the oldest
syntax merely as a badge. Conversely, require C11 or newer only for a specific
benefit that is worth narrowing compatibility. Select the dialect explicitly
and check extensions rather than relying on a compiler's changing default.
The WG14 C99 draft and GCC dialect documentation provide the language references.[^c99][^dialect]

Language syntax is only one compatibility axis. `openat`, Linux procfs,
`CLOCK_BOOTTIME`, libc interfaces, CPU architecture, dynamic loader and minimum
kernel behaviour need their own declared baseline. For example, `openat` has
feature-test requirements, and the library containing `clock_gettime` differs
across older glibc releases.[^open][^clock] A C99 build is not automatically a
binary for every old Linux machine.

The installed shape would remain **one executable plus the small Bash SSH
profile hook**, at most two active files. Preserve the hook's interactive SSH,
login-shell, terminal and once-per-session gates. No daemon, plugin system,
network dependency, package installation or privileged collector belongs in the
login path. Build tools, tests and reports are development artifacts.

There would be separate, explicitly supported binaries for each architecture
and ABI combination. A static libc build is an option to evaluate, not a claim
of universal compatibility. Test it on the declared systems. Keep readable C
source available even when users install a binary.

Persistent customization is an unresolved constraint for that alternative. A
binary cannot offer the same edit-and-run experience as V4's Python defaults.
Before claiming equivalent usability, choose how settings survive upgrades
within the two-file limit: for example, a strictly validated literal settings
block in the existing hook, or clearly documented company-specific compiled
defaults with CLI overrides. Do not quietly add a third configuration file,
execute arbitrary configuration expressions, or require recompilation for an
ordinary setting without explaining that tradeoff.

## 4. We made the numbers faster and less trustworthy

### Arithmetic and parsing

Python integers have arbitrary precision; fixed-width C arithmetic needs
explicit overflow handling.[^python] A naive `bytes * 1,000,000,000 / age_ns`
overflows an unsigned 64-bit intermediate after roughly 18.4 GB
of accumulated bytes. This is an ordinary disk-copy scale, not an exotic test.
Signed overflow is more dangerous because it is undefined by the C language.[^c99]

Use checked arithmetic with documented units. Quotient/remainder calculations,
careful cancellation or a tested wider intermediate may be appropriate. If a
compiler-specific 128-bit type is used, isolate it behind a small arithmetic
function and provide a verified fallback or an explicit target restriction.
Test combined CPU counters, nanosecond conversions, zero/young ages, very large
I/O counters and ties. Do not substitute floating-point calculations without
checking rounding and ranking against the integer reference.

Parse signed RSS correctly before converting pages to bytes or KiB; a negative
value must not become enormous apparent memory usage. Read the actual clock-tick
and page sizes. Parse `/proc/PID/stat` around the command-field delimiter rather
than splitting the whole record on spaces. The documented fields have different
signedness and units, and RSS is an inexpensive approximate count.[^stat]

Every parser must distinguish a complete zero from unavailable, malformed,
truncated or partial input. Bound buffers, reserve their terminators, validate
numeric endpoints and handle short reads and `EINTR`. One successful `read()`
does not promise the requested byte count.[^read] Never let a convenient fixed
buffer silently manufacture a complete observation.

### Identity, visibility and metric meaning

Retain the process-directory descriptor approach. An open proc descriptor does
not prevent PID reuse, but operations on it do not switch to the new process
assigned that PID. Later owner lookups still need a start-time check.[^proc]
Keep ownership unknown when identity cannot be verified; do not guess it from
the proc directory's owner. Continue avoiding network-backed name lookup for
process leaders.

Preserve lifetime CPU and storage-I/O averages, current approximate RSS, explicit
coverage and the exclusion of the observer itself. Read the age clock adjacent
to each relevant observation; a timestamp taken before a long scan biases young
processes. `CLOCK_BOOTTIME` includes suspend time, unlike ordinary monotonic time;
clock choices must remain consistent with the start-time domain.[^clock]

C cannot grant access to unreadable process I/O. Nor can it make `read_bytes` and
`write_bytes` equivalent to system-call byte counts or physical-device transfer
rates. The kernel's I/O fields have storage-layer, permission and accounting
qualifications.[^io] Preserve those meanings. In particular, our test
environment's verified read/write calls with zero storage-byte counters do not
qualify physical disk throughput measurement. Test that separately on suitable
block-backed storage; never replace the zeros with fabricated rates.

## 5. We broke the login path while optimizing it

Keep one monotonic overall allowance and clear per-provider limits. Kill and
reap timed-out provider groups, close pipe ends on every path and propagate
partial state into both the human display and JSON diagnostics. A signal is not
a guarantee that a task blocked in uninterruptible kernel I/O exits immediately;
Linux explicitly exposes that waiting state.[^stat] Neither C nor Python should
promise an absolute two-second wall-clock bound across arbitrary kernel stalls.

The output contract includes bytes and cells. Preserve the shared frame width,
margins, ASCII fallback, `NO_COLOR`, supported terminal detection, clipping,
wrapping and variable row counts. Keep observations as sanitized data, use
literal formatting strings, and continue displaying process names without
reading command-line arguments. Do not introduce a background or terminal
escape that changes the user's shell presentation after the greeting.

Buffering output can reduce writes, but output-buffer growth must be checked.
Handle broken pipes and partial writes. The optional greeting must never prevent
a shell from opening or contaminate remote command, SCP/SFTP or noninteractive
output. Installation must retain ownership checks, preserved settings, backups
and ordinary-failure rollback. Atomic replacement of each file remains different
from a crash-atomic two-file transaction.

## 6. We shipped a faster happy path and an unmaintainable failure path

Use small, explicit interfaces: settings validation, observations, collectors,
selection, formatting and management. A single source file can still have clear
commented sections and typed structures. Record ownership of every allocation
and file descriptor. Prefer obvious cleanup paths over macro-heavy abstraction,
handwritten allocators or clever parser tricks whose benefit has not been
measured. Error status should travel with the observation, not disappear into a
zero-initialized structure.

The existing fixtures and exact PTY transcripts would be the first acceptance
gate, before performance comparison. Require default parity, adaptive zero/one/
two/three rows, uncapped sessions, narrow terminals, colours, missing providers,
permission denial, malformed input, process churn, clock boundaries and install/
uninstall failure handling. Add allocation failures, descriptor exhaustion,
short reads/writes and repeated-run leak checks specifically for C.

Run independent GCC and Clang builds, strict warnings, address/undefined-behaviour
sanitizers and leak checks where supported. Compiler instrumentation can detect
important memory errors, but a clean run is evidence for exercised paths, not a
proof of safety.[^sanitize] Fuzz parser entry points with the regression fixture
corpus and retain minimized failing inputs. Measure release builds separately;
do not compare an instrumented C build against ordinary Python.

Finally, repeat feature-complete end-to-end and stage measurements under real
process populations and bounded CPU, RAM and I/O workloads. Count incomplete
results separately from fast complete results. Hold feature settings, visibility,
privilege, terminal mode and workload conditions constant. Report cold-start and
steady-state distributions without turning a single favourable run into a
performance guarantee.

## 7. We lost auditability when distribution became binary

Publish source, exact compiler/linker versions, target ABI, flags, dependency
inventory/SBOM, checksums and a build recipe beside each binary. Record source
revision and build inputs. Control timestamps and embedded paths; tools that
support `SOURCE_DATE_EPOCH` help, but reproducibility must be demonstrated by
rebuilding and comparing artifacts.[^repro]

Retain EXT-IT attribution and the applicable Apache-2.0 notices, and inventory
any newly linked code and its licence obligations before distributing it.
Apache-2.0's redistribution conditions remain relevant to derived material.[^apache]
The executable, hook and installation receipts must identify the same release.

**Decision rule:** maintain Python unless representative evidence identifies a
problem worth solving and a complete alternative demonstrably solves it. If C
remains faster only in a reduced scanner, or gains little after provider and
kernel costs are included, keep the existing implementation and its simpler
source-level deployment.

## Primary references

[^proc]: Linux kernel, [The /proc Filesystem](https://docs.kernel.org/filesystems/proc.html), process descriptors and PID reuse.
[^stat]: Linux man-pages, [proc_pid_stat(5)](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html), field formats, units, RSS and process state.
[^io]: Linux man-pages, [proc_pid_io(5)](https://man7.org/linux/man-pages/man5/proc_pid_io.5.html), storage accounting and access restrictions.
[^clock]: Linux man-pages, [clock_gettime(2)](https://man7.org/linux/man-pages/man2/clock_gettime.2.html), clock domains and historical library requirements.
[^open]: Linux man-pages, [open(2)/openat(2)](https://man7.org/linux/man-pages/man2/openat.2.html), descriptor-relative access and feature-test requirements.
[^read]: Linux man-pages, [read(2)](https://man7.org/linux/man-pages/man2/read.2.html), short reads and interrupted calls.
[^python]: Python documentation, [Numeric types](https://docs.python.org/3/library/stdtypes.html#numeric-types-int-float-complex), integer precision.
[^c99]: ISO WG14, [N1256: C99 plus technical corrigenda](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1256.pdf), integer types and arithmetic rules.
[^dialect]: GCC, [C dialect options](https://gcc.gnu.org/onlinedocs/gcc/C-Dialect-Options.html).
[^sanitize]: GCC, [Instrumentation options](https://gcc.gnu.org/onlinedocs/gcc/Instrumentation-Options.html).
[^repro]: Reproducible Builds, [SOURCE_DATE_EPOCH](https://reproducible-builds.org/docs/source-date-epoch/).
[^apache]: Apache Software Foundation, [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0), redistribution conditions.
