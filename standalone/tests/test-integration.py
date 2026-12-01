#!/usr/bin/env python3
"""Isolated install lifecycle and real loopback OpenSSH qualification.

Development tooling only. Uses private bwrap mounts; never changes host /etc,
/usr/local, SSH policy or services. All private keys and test roots are removed.
"""
import argparse
import contextlib
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import pwd
import re
import select
import shutil
import socket
import statistics
import struct
import subprocess
import tarfile
import tempfile
import termios
import time

ROOT = Path(__file__).resolve().parents[1]
LOGIN_USER = pwd.getpwuid(os.getuid()).pw_name
LOGIN_HOME = "/var/lib/workshop-ssh-test"  # Created only inside the private /var.
RESULTS = []
SSH_BENCHMARK = {}


def check(name, condition, detail=None):
    RESULTS.append({"name": name, "passed": bool(condition), "detail": detail})
    print(("PASS " if condition else "FAIL ") + name, flush=True)


def blocked(name, detail):
    RESULTS.append({"name": name, "passed": None, "status": "blocked", "detail": detail})
    print("BLOCKED " + name + ": " + detail, flush=True)


def write(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def terminal(command, input_text="", timeout=12, env=None):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 80, 0, 0))
    p = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave,
                         env=env, start_new_session=True)
    os.close(slave)
    output = bytearray()
    sent = False
    start = time.monotonic()
    try:
        while time.monotonic() - start < timeout:
            ready, _, _ = select.select([master], [], [], .05)
            if ready:
                try:
                    data = os.read(master, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        break
                    raise
                if not data:
                    break
                output.extend(data)
            if not sent and input_text and (b"WM_TEST_PROMPT>" in output or time.monotonic() - start > 2):
                os.write(master, input_text.encode())
                sent = True
            if p.poll() is not None and not ready:
                break
        else:
            p.kill()
            raise TimeoutError("PTY command exceeded test deadline")
    finally:
        os.close(master)
        if p.poll() is None:
            p.terminate()
        p.wait(timeout=3)
    return p.returncode, output.decode("utf-8", "replace")


def header_count(output):
    return len(re.findall(r"Interactive [|/] Workshop", output))


def plain(output):
    return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output).replace("\r", "")


class Sandbox:
    def __init__(self, path, runtime, root=False):
        self.path, self.runtime, self.root = path, runtime, root
        for d in ("etc", "home", "run", "var", "tmp", "local"):
            (path / d).mkdir(parents=True, exist_ok=True)
        (path / LOGIN_HOME.lstrip("/")).mkdir(parents=True)
        (path / "var/run").symlink_to("/run")
        write(path / "run/utmp", "", 0o664)
        write(path / "var/log/wtmp", "", 0o664)
        for name in ("passwd", "group", "nsswitch.conf", "hosts", "resolv.conf", "os-release"):
            source = Path("/etc") / name
            if source.exists():
                write(path / "etc" / name, source.read_text())
        passwd = (path / "etc/passwd").read_text().splitlines()
        passwd = [":".join(line.split(":")[:5] + [LOGIN_HOME, "/bin/bash"])
                  if line.startswith(LOGIN_USER + ":") else line for line in passwd]
        write(path / "etc/passwd", "\n".join(passwd) + "\n")
        if not root:
            # Rootless userns maps only our UID/GID. Give the private tty group
            # that mapped GID so OpenSSH can set ownership of its own PTYs.
            groups = (path / "etc/group").read_text().splitlines()
            groups = [f"tty:x:{os.getgid()}:" if line.startswith("tty:") else line for line in groups]
            write(path / "etc/group", "\n".join(groups) + "\n")
        write(path / "etc/motd", "EXISTING CORPORATE NOTICE\n")
        write(path / "etc/issue", "EXISTING CONSOLE NOTICE\n")
        write(path / "etc/ssh/sshd_config", "# EXISTING SSH POLICY\n")
        write(path / "etc/profile", '''# Private test profile; captures relevant caller state.
wm_before=$(set +o; shopt -p; trap -p; umask; printf '%s\\n' "$PATH" "${LANG-}" "${LC_ALL-}" "$IFS" "$PWD"; declare -F)
if [ -r /etc/profile.d/workshop-motd.sh ]; then . /etc/profile.d/workshop-motd.sh; fi
wm_after=$(set +o; shopt -p; trap -p; umask; printf '%s\\n' "$PATH" "${LANG-}" "${LC_ALL-}" "$IFS" "$PWD"; declare -F)
if [ "$wm_before" != "$wm_after" ]; then printf '__SHELL_STATE_CHANGED__\\n'; fi
unset wm_before wm_after
''')
        write(path / "home/.bash_profile", "bind 'set enable-bracketed-paste off' 2>/dev/null || :\nPS1='WM_TEST_PROMPT> '\n")
        (path / "etc/profile.d").mkdir(exist_ok=True)
        (path / "run/sshd").mkdir(exist_ok=True)

    def command(self, *args, overrides=()):
        out = ["bwrap", "--unshare-user", "--unshare-pid", "--unshare-uts", "--die-with-parent"]
        if self.root:
            out += ["--uid", "0", "--gid", "0"]
        out += ["--ro-bind", "/", "/"]
        for local, target in (("etc", "/etc"), ("run", "/run"), ("var", "/var"),
                              ("home", LOGIN_HOME), ("tmp", "/tmp"), ("local", "/usr/local")):
            out += ["--bind", str(self.path / local), target]
        out += ["--proc", "/proc", "--dev", "/dev"]
        for local, target in overrides:
            out += ["--ro-bind", str(local), target]
        return out + list(args)

    def run(self, *args, overrides=()):
        return subprocess.run(self.command(*args, overrides=overrides),
                              capture_output=True, text=True, timeout=20)


def installation_tests(base, runtime):
    box = Sandbox(base / "install", runtime, root=True)
    target = box.path / "etc/profile.d/workshop-motd.sh"
    source = str(runtime)
    malformed = box.path / "malformed.sh"
    # Same management dispatch but a syntax error at EOF: installation must
    # reject the staged source instead of relying on inherited errexit state.
    malformed.write_text(runtime.read_text() + "\nif then\n")
    # The program's outer OR handler suppresses implicit errexit, so this
    # regression exercises the real CLI and its explicit error checks.
    r = box.run("/bin/bash", str(malformed), "--install")
    check("malformed_source_refused_in_or_context", r.returncode != 0 and not target.exists())
    r = box.run("/bin/bash", source, "--install")
    check("fresh_install", r.returncode == 0 and target.exists(), r.stderr or r.stdout)
    if r.returncode:
        return
    check("installed_bytes_match", digest(target) == digest(runtime))
    r = box.run("stat", "-c", "%u:%g:%a", "/etc/profile.d/workshop-motd.sh")
    check("installed_root_0644", r.stdout.strip() == "0:0:644", r.stdout.strip())
    r = box.run("/bin/bash", source, "--install")
    check("repeat_install", r.returncode == 0 and digest(target) == digest(runtime))
    r = box.run("/bin/bash", "/etc/profile.d/workshop-motd.sh", "--uninstall")
    check("uninstall", r.returncode == 0 and not target.exists(), r.stderr)
    r = box.run("/bin/bash", source, "--uninstall")
    check("repeat_uninstall", r.returncode == 0)
    check("notices_and_ssh_preserved", (box.path / "etc/motd").read_text() == "EXISTING CORPORATE NOTICE\n"
          and (box.path / "etc/issue").read_text() == "EXISTING CONSOLE NOTICE\n"
          and (box.path / "etc/ssh/sshd_config").read_text() == "# EXISTING SSH POLICY\n")
    write(target, "# foreign file\n")
    r = box.run("/bin/bash", source, "--install")
    check("foreign_target_refused", r.returncode != 0 and target.read_text() == "# foreign file\n")
    target.unlink()
    target.symlink_to("/etc/motd")
    r = box.run("/bin/bash", source, "--install")
    check("symlink_target_refused", r.returncode != 0 and target.is_symlink())
    target.unlink()

    # These files were delivered in the predecessor package. Their precise
    # hashes exercise the managed migration; systemctl is explicitly mocked.
    archive = ROOT / "tests/fixtures/legacy.tar.gz"
    if not archive.exists():
        check("migration_fixture_available", False, "Prior reviewed package not present")
        return
    paths = {
        "/etc/update-motd.d/10-system-info": "10-system-info.sh",
        "/etc/motd.conf": "motd.conf",
        "/usr/local/lib/motd-workshop/workshop_metrics.py": "workshop_metrics.py",
        "/usr/local/lib/motd-workshop/workshop_display.py": "workshop_display.py",
        "/usr/local/bin/motd-workshop": "motd-workshop",
        "/etc/systemd/system/motd-workshop.service": "motd-workshop.service",
        "/etc/systemd/system/motd-workshop.timer": "motd-workshop.timer",
    }
    def host_path(path):
        if path.startswith("/usr/local/"):
            return box.path / "local" / path[len("/usr/local/"):]
        return box.path / path.lstrip("/")
    with tarfile.open(archive, "r:gz") as tar:
        for path, origin in paths.items():
            write(host_path(path), tar.extractfile(origin).read().decode())
    hook = '''# Managed by motd-workshop (Interactive verbose EXT-IT extension).
case $- in *i*) ;; *) return ;; esac
[ -n "${PS1:-}" ] || return
[ -x /usr/local/bin/motd-workshop ] && /usr/local/bin/motd-workshop
'''
    write(box.path / "etc/profile.d/zz-motd.sh", hook)
    state = box.path / "var/backups/motd-workshop"
    write(state / "state", "motd-workshop-v1\n", 0o600)
    for path in paths:
        if path.startswith("/usr/local/") or path.startswith("/etc/systemd/"):
            write(state / ("owned-" + Path(path).name + ".sha256"), digest(host_path(path)) + "\n", 0o600)
    write(box.path / "run/motd-workshop/snapshot.json", "{}\n")
    (box.path / "run/systemd/system").mkdir(parents=True)
    mock = box.path / "systemctl"
    write(mock, '#!/bin/sh\nprintf "%s\\n" "$*" >> /run/systemctl.calls\nexit 0\n', 0o755)
    overrides = [(mock, "/usr/bin/systemctl")]
    native = host_path("/etc/update-motd.d/10-system-info")
    original_native = native.read_text()
    native.write_text(original_native + "# outside modification\n")
    r = box.run("/bin/bash", source, "--install", overrides=overrides)
    check("modified_native_refused_before_changes", r.returncode != 0 and not target.exists()
          and not (box.path / "run/systemctl.calls").exists())
    native.write_text(original_native)
    (state / "state").unlink()
    r = box.run("/bin/bash", source, "--install", overrides=overrides)
    check("unowned_legacy_extension_refused", r.returncode != 0 and not target.exists()
          and not (box.path / "run/systemctl.calls").exists())
    write(state / "state", "motd-workshop-v1\n", 0o600)
    metric = host_path("/usr/local/lib/motd-workshop/workshop_metrics.py")
    original = metric.read_text()
    metric.write_text(original + "# outside modification\n")
    r = box.run("/bin/bash", source, "--install", overrides=overrides)
    check("modified_legacy_refused_before_changes", r.returncode != 0 and not target.exists()
          and not (box.path / "run/systemctl.calls").exists())
    metric.write_text(original)
    write(mock, '#!/bin/sh\nprintf "%s\\n" "$*" >> /run/systemctl.calls\nexit 1\n', 0o755)
    r = box.run("/bin/bash", source, "--install", overrides=overrides)
    check("failed_timer_stop_prevents_publication", r.returncode != 0 and not target.exists()
          and all(host_path(path).exists() for path in paths))
    # The failed attempt preserved a recovery copy, which is intentionally
    # retained in production; clear only this private test copy before success.
    shutil.rmtree(box.path / "var/backups/workshop-motd", ignore_errors=True)
    (box.path / "run/systemctl.calls").unlink(missing_ok=True)
    write(mock, '#!/bin/sh\nprintf "%s\\n" "$*" >> /run/systemctl.calls\nexit 0\n', 0o755)
    r = box.run("/bin/bash", source, "--install", overrides=overrides)
    check("managed_verbose_migration", r.returncode == 0 and target.exists(), r.stderr or r.stdout)
    check("legacy_runtime_removed", all(not host_path(path).exists() for path in paths)
          and not (box.path / "etc/profile.d/zz-motd.sh").exists())
    backups = list((box.path / "var/backups/workshop-motd").glob("migration-*"))
    check("migration_backup_complete", len(backups) == 1 and all((backups[0] / path.lstrip("/")).is_file() for path in paths))
    calls = (box.path / "run/systemctl.calls").read_text() if (box.path / "run/systemctl.calls").exists() else ""
    check("owned_timer_retirement_requested", "stop motd-workshop.timer motd-workshop.service" in calls
          and "disable motd-workshop.timer" in calls and "daemon-reload" in calls)
    r = box.run("/bin/bash", source, "--install", overrides=overrides)
    check("post_migration_reinstall", r.returncode == 0 and len(list((box.path / "var/backups/workshop-motd").glob("migration-*"))) == 1)
    r = box.run("/bin/bash", source, "--uninstall", overrides=overrides)
    check("post_migration_uninstall_preserves_backup", r.returncode == 0 and not target.exists()
          and backups[0].exists() and (box.path / "etc/motd").read_text() == "EXISTING CORPORATE NOTICE\n")


def ssh_tests(base, runtime, transcripts):
    box = Sandbox(base / "ssh", runtime)
    write(box.path / "etc/profile.d/workshop-motd.sh", runtime.read_text())
    for name in ("host", "client"):
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(box.path / name)], check=True)
    write(box.path / "authorized_keys", (box.path / "client.pub").read_text())
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    config = box.path / "sshd_config"
    write(config, f'''Port {port}
ListenAddress 127.0.0.1
HostKey {box.path}/host
PidFile /run/sshd.pid
AuthorizedKeysFile {box.path}/authorized_keys
StrictModes no
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
PrintMotd no
PrintLastLog no
AllowUsers {LOGIN_USER}
AcceptEnv NO_COLOR TERM
Subsystem sftp internal-sftp
LogLevel ERROR
''')
    common = ["-F", "/dev/null", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
              "-o", "LogLevel=ERROR", "-o", "BatchMode=yes", "-o", "ConnectTimeout=3", "-i", str(box.path / "client")]
    ssh = ["ssh"] + common + ["-p", str(port)]
    host = LOGIN_USER + "@127.0.0.1"
    env = dict(os.environ, TERM="xterm-256color")
    env.pop("NO_COLOR", None)
    server_log = (box.path / "sshd.log").open("w")
    server = subprocess.Popen(box.command("/usr/sbin/sshd", "-D", "-e", "-f", str(config)), stdout=server_log, stderr=server_log)
    master = None
    try:
        for _ in range(40):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.1):
                    break
            except OSError:
                if server.poll() is not None:
                    raise RuntimeError("Private sshd failed: " + (box.path / "sshd.log").read_text())
                time.sleep(.05)
        r = subprocess.run(ssh + [host, "printf __REMOTE_OK__"], capture_output=True, text=True, timeout=8)
        check("real_ssh_command_no_motd", r.returncode == 0 and r.stdout == "__REMOTE_OK__", r.stderr)
        code, output = terminal(ssh + ["-tt", host, "printf __TTY_COMMAND_OK__"], env=env)
        check("real_ssh_forced_tty_command_no_motd", code == 0 and plain(output).strip() == "__TTY_COMMAND_OK__", plain(output)[-500:])
        for n in (1, 2):
            code, output = terminal(ssh + ["-tt", host], "printf '__LOGIN_OK__\\n'; exit\n", env=env)
            transcripts[f"ssh-login-{n}.ansi"] = output
            text = plain(output)
            count = header_count(text)
            check(f"real_ssh_login_{n}_exactly_once", code == 0 and count == 1 and "__LOGIN_OK__" in text, {"exit": code, "headers": count})
            check(f"real_ssh_login_{n}_shell_state_preserved", "__SHELL_STATE_CHANGED__" not in text)
            check(f"real_ssh_login_{n}_current_session_fallback", "current SSH" in text and "Current sessions (1;" in text)
        code, output = terminal(ssh + ["-tt", host], "bash -lic 'printf \"__NESTED_LOGIN_OK__\\n\"'; bash -ic 'printf \"__SUBSHELL_OK__\\n\"'; exit\n", env=env)
        transcripts["ssh-nested.ansi"] = output
        check("real_ssh_nested_shells_no_repeat", code == 0 and header_count(plain(output)) == 1)
        code, output = terminal(ssh + ["-tt", host], "exit\n", env=dict(env, TERM="dumb"))
        transcripts["ssh-dumb.ansi"] = output
        check("real_ssh_dumb_terminal_plain", code == 0 and header_count(plain(output)) == 1 and "\x1b" not in output)
        code, output = terminal(ssh + ["-o", "SendEnv=NO_COLOR", "-tt", host], "exit\n", env=dict(env, NO_COLOR="1"))
        check("real_ssh_no_color", code == 0 and header_count(plain(output)) == 1 and "\x1b" not in output)
        control = str(box.path / "control")
        master = subprocess.Popen(ssh + ["-M", "-S", control, "-N", host], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(40):
            if Path(control).exists():
                break
            time.sleep(.05)
        for n in (1, 2):
            code, output = terminal(ssh + ["-S", control, "-tt", host], "exit\n", env=env)
            transcripts[f"ssh-multiplexed-{n}.ansi"] = output
            if "muxclient: socket(): Operation not permitted" in output:
                blocked(f"real_ssh_multiplexed_login_{n}_once", "Execution environment denied OpenSSH's Unix control socket before the remote session could start")
            else:
                check(f"real_ssh_multiplexed_login_{n}_once", code == 0 and header_count(plain(output)) == 1,
                      {"code": code, "headers": header_count(plain(output)), "tail": plain(output)[-300:]})
        # Paired connection-to-exit times for real interactive shell sessions.
        # Each trial includes a fresh authenticated SSH connection.
        enabled, disabled = [], []
        hook_path = box.path / "etc/profile.d/workshop-motd.sh"
        hidden = box.path / "etc/profile.d/workshop-motd.disabled"
        for i in range(10):
            order = (True, False) if i % 2 == 0 else (False, True)
            for active in order:
                if not active:
                    hook_path.rename(hidden)
                start = time.monotonic()
                try:
                    code, output = terminal(ssh + ["-tt", host], "exit\n", env=env)
                    elapsed = (time.monotonic() - start) * 1000
                    if code or header_count(plain(output)) != int(active):
                        raise RuntimeError("SSH benchmark trial failed greeting/exit validation")
                    (enabled if active else disabled).append(elapsed)
                finally:
                    if not active:
                        hidden.rename(hook_path)
        SSH_BENCHMARK.update({
            "method": "10 paired alternating fresh authenticated interactive SSH connections per variant; starts at client launch, ends at session exit after first prompt; no PAM; isolated small PID namespace",
            "with_motd_ms": enabled, "without_motd_ms": disabled,
            "median_with_motd_ms": statistics.median(enabled),
            "median_without_motd_ms": statistics.median(disabled),
            "median_paired_difference_ms": statistics.median(a-b for a,b in zip(enabled, disabled)),
        })
        check("real_ssh_benchmark_completed", len(enabled) == len(disabled) == 10)
        source = box.path / "transfer-source.bin"
        payload = b"SFTP/SCP data must not contain an MOTD.\x00\xff\n" * 71
        source.write_bytes(payload)
        for legacy, label in ((False, "sftp"), (True, "legacy_scp")):
            scp = ["scp"] + (["-O"] if legacy else []) + common + ["-P", str(port)]
            remote = f"{host}:{LOGIN_HOME}/{label}.bin"
            r1 = subprocess.run(scp + [str(source), remote], capture_output=True, timeout=10)
            dest = box.path / f"returned-{label}.bin"
            r2 = subprocess.run(scp + [remote, str(dest)], capture_output=True, timeout=10)
            check(f"real_{label}_byte_exact_roundtrip", r1.returncode == r2.returncode == 0 and dest.exists() and dest.read_bytes() == payload,
                  (r1.stderr + r2.stderr).decode("utf-8", "replace"))
        # Local shell startup uses the same private /etc but no SSH variables.
        local_env = dict(env)
        for key in list(local_env):
            if key.startswith("SSH_") or key.startswith("_WORKSHOP_"):
                local_env.pop(key)
        code, output = terminal(box.command("/usr/bin/env", "-u", "SSH_CONNECTION", "-u", "SSH_TTY", "/bin/bash", "-lic", "printf __LOCAL_OK__"), env=local_env)
        check("local_login_terminal_silent", code == 0 and "Interactive | Workshop" not in plain(output) and "__LOCAL_OK__" in output)
        r = box.run("/bin/dash", "-c", ". /etc/profile.d/workshop-motd.sh; printf __DASH_OK__")
        check("non_bash_source_safe", r.returncode == 0 and r.stdout == "__DASH_OK__", r.stderr)
        for tool in ("rsync", "tmux", "screen"):
            if shutil.which(tool) is None:
                blocked("real_" + tool + "_integration", tool + " is not installed in this execution environment")
    finally:
        if master is not None:
            master.terminate()
            master.communicate(timeout=3)
        server.terminate()
        server.wait(timeout=3)
        server_log.close()
        transcripts["ssh-server.log"] = (box.path / "sshd.log").read_text()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime", type=Path, default=ROOT / "workshop-motd.sh")
    p.add_argument("--only", choices=("all", "ssh", "install"), default="all")
    args = p.parse_args()
    if os.getuid() == 0:
        p.error("Run this development harness as an ordinary user; bwrap supplies private root only for installation checks")
    runtime = args.runtime.resolve()
    if not runtime.is_file():
        p.error("runtime does not exist")
    source_hash = digest(runtime)
    transcripts = {}
    started = time.monotonic()
    try:
        (ROOT / ".work").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="workshop-qualification-", dir=ROOT / ".work") as directory:
            base = Path(directory)
            if args.only in ("all", "install"):
                installation_tests(base, runtime)
            if args.only in ("all", "ssh"):
                ssh_tests(base, runtime, transcripts)
    except Exception as exc:
        check("harness_completion", False, repr(exc))
    check("runtime_source_unchanged_during_tests", digest(runtime) == source_hash)
    evidence = ROOT / "evidence"
    evidence.mkdir(exist_ok=True)
    for name, output in transcripts.items():
        (evidence / name).write_text(output)
    report = {
        "runtime_sha256": source_hash,
        "platform": subprocess.run(["uname", "-srm"], capture_output=True, text=True).stdout.strip(),
        "ssh_version": subprocess.run(["ssh", "-V"], capture_output=True, text=True).stderr.strip(),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "isolation": "bwrap private writable system directories; read-only host root; user/PID/UTS namespaces; ephemeral loopback sshd; all test directories/private keys removed",
        "systemctl": "Mocked only for legacy service retirement in installer qualification; real SSH protocol was exercised",
        "ssh_latency_benchmark": SSH_BENCHMARK,
        "limitations": ["Test sshd used UsePAM=no; no actual host PAM session integration was exercised.",
                        "Rootless namespace maps only the invoking host UID; cross-UID process visibility is not established by these tests.",
                        "This run covers the installed Debian 13 / Bash 5.2 / OpenSSH versions, not every proposed platform."],
        "checks": RESULTS,
        "passed": bool(RESULTS) and all(r["passed"] is not False for r in RESULTS),
        "passed_checks": sum(r["passed"] is True for r in RESULTS),
        "blocked_checks": sum(r["passed"] is None for r in RESULTS),
    }
    report_name = "integration.json" if args.only == "all" else "integration-" + args.only + ".json"
    (evidence / report_name).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": report["passed"], "checks": len(RESULTS), "elapsed": report["elapsed_seconds"]}))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
