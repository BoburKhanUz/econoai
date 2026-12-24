"""Parts of the stdlib-only ops scripts (scripts/backup.py, scripts/bench_llm.py) that need no Docker,
no database and no model server."""

import ast
import hashlib
import importlib.util
import json
import pathlib

import pytest

SCRIPTS = pathlib.Path(__file__).resolve().parents[4] / "scripts"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"ops_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "name", ["backup", "backup_check", "bench_llm", "gpu_monitor", "smoke_test", "warm_cache"]
)
def test_scripts_parse_as_python_3_10(name):
    """The demo laptop's system python3 may be 3.10 (Ubuntu 22.04 based Zorin OS 17)."""
    ast.parse((SCRIPTS / f"{name}.py").read_text(encoding="utf-8"), feature_version=(3, 10))


def test_backup_does_not_use_python_3_11_only_datetime_utc():
    assert "dt.UTC" not in (SCRIPTS / "backup.py").read_text(encoding="utf-8")


def _fake_backup(tmp_path: pathlib.Path) -> pathlib.Path:
    target = tmp_path / "econoai-20270101-000000"
    target.mkdir()
    files = {}
    for name, data in (("db.dump", b"PGDMP fake"), ("files.tar", b"tar fake")):
        (target / name).write_bytes(data)
        files[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    manifest = {"format": 1, "created_at": "2027-01-01T00:00:00+00:00", "files": files}
    (target / "manifest.json").write_text(json.dumps(manifest))
    return target


def test_backup_verify_accepts_an_intact_backup_and_rejects_a_changed_file(tmp_path):
    backup = load("backup")
    target = _fake_backup(tmp_path)
    assert backup.verify(target)["format"] == 1
    (target / "files.tar").write_bytes(b"tar faKe")  # same size, different content
    with pytest.raises(backup.BackupError, match="files.tar"):
        backup.verify(target)


def test_backup_verify_rejects_a_folder_without_manifest(tmp_path):
    backup = load("backup")
    with pytest.raises(backup.BackupError):
        backup.verify(tmp_path)


def test_restore_without_yes_changes_nothing(monkeypatch, capsys):
    backup = load("backup")
    monkeypatch.setattr(backup, "compose", lambda *a, **k: pytest.fail("docker compose must not run"))
    monkeypatch.setattr("sys.argv", ["backup.py", "restore", "somewhere"])
    assert backup.main() == 2
    assert "--yes" in capsys.readouterr().out


def test_bench_nvidia_smi_parsing_tolerates_missing_values():
    bench = load("bench_llm")
    ok = bench.parse_nvidia_smi("NVIDIA GeForce RTX 3060 Laptop GPU, 6144, 5120, 87, 550.54\n")
    assert ok["gpus"][0]["memory_total_mb"] == 6144 and ok["gpus"][0]["memory_used_mb"] == 5120
    na = bench.parse_nvidia_smi("NVIDIA GeForce RTX 3060 Laptop GPU, 6144, [N/A], [N/A], 550.54")
    assert na["gpus"][0]["memory_used_mb"] is None
    assert "error" in bench.parse_nvidia_smi("unexpected output")


def test_bench_never_uses_an_environment_proxy_for_the_local_ollama(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:3128")
    bench = load("bench_llm")  # the opener is built at import, with the proxy variable set
    proxies = [h.proxies for h in bench._OPENER.handlers if type(h).__name__ == "ProxyHandler"]
    assert all(not p for p in proxies)  # urllib's default opener would have used HTTP_PROXY


# ---------------------------------------------------------------- gpu_monitor.py (fake nvidia-smi, no GPU)


def test_gpu_monitor_decodes_throttle_reasons():
    gm = load("gpu_monitor")
    assert gm.decode_reasons("0x0000000000000024") == ["sw_power_cap", "sw_thermal_slowdown"]
    assert gm.decode_reasons("0x0000000000000001") == ["gpu_idle"]
    assert gm.decode_reasons("[Not Supported]") == []


def _row(gm, temp, util, clock, reasons):
    values = [
        "2026/12/24 10:00:00.000",
        str(temp),
        str(util),
        str(clock),
        "1702",
        "60.1",
        "80.00",
        "4700",
        "P0",
        reasons,
    ]
    return dict(zip([*gm.FIELDS, "clocks_event_reasons.active"], values, strict=True))


def test_gpu_monitor_summary_names_thermal_throttling_while_busy():
    gm = load("gpu_monitor")
    rows = [
        _row(gm, 52, 0, 210, "0x0000000000000001"),  # idle: not counted as busy
        _row(gm, 86, 97, 900, "0x0000000000000020"),
        _row(gm, 87, 98, 885, "0x0000000000000060"),
        _row(gm, 80, 95, 1500, "0x0000000000000000"),
    ]
    lines = gm.summarize(rows)
    assert lines[0] == "samples: 4, GPU busy (>= 50% utilization) in 3"
    assert "temperature: min 52 C, max 87 C" in lines
    assert "graphics clock while busy: min 885 MHz, median 900 MHz (max possible 1702 MHz)" in lines
    assert lines[-1] == (
        "SLOWDOWN: the GPU was throttled while busy: hw_thermal_slowdown in 1 of 3 busy samples, "
        "sw_thermal_slowdown in 2 of 3 busy samples"
    )


def test_gpu_monitor_summary_without_throttling_says_so():
    gm = load("gpu_monitor")
    lines = gm.summarize([_row(gm, 70, 99, 1650, "0x0000000000000000")])
    assert lines[-1] == "no thermal or power throttling while busy"
    assert gm.summarize([]) == ["no samples recorded"]


def test_gpu_monitor_runs_a_command_and_writes_every_sample(tmp_path):
    """End to end with a fake nvidia-smi on PATH: older driver (only clocks_throttle_reasons)."""
    import os
    import subprocess
    import sys

    fake = tmp_path / "nvidia-smi"
    fake.write_text(
        "#!/bin/sh\n"
        'case "$1" in *clocks_event_reasons*) echo "Field not valid" >&2; exit 2;; esac\n'
        'echo "2026/12/24 10:00:00.000, 85, 99, 900, 1702, 60.1, 80.00, 4700, P0, 0x0000000000000020"\n'
    )
    fake.chmod(0o755)
    out = tmp_path / "gpu.csv"
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    r = subprocess.run(  # noqa: S603 — the script under test, with a fake nvidia-smi
        [
            sys.executable,
            str(SCRIPTS / "gpu_monitor.py"),
            "--interval",
            "0.2",
            "--out",
            str(out),
            "--",
            sys.executable,
            "-c",
            "import time; time.sleep(0.7); raise SystemExit(3)",
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert r.returncode == 3  # the command's exit code
    assert "SLOWDOWN: the GPU was throttled while busy: sw_thermal_slowdown" in r.stdout
    header, *samples = out.read_text().splitlines()
    assert header.endswith("pstate,clocks_throttle_reasons.active") and len(samples) >= 2


def test_gpu_monitor_without_nvidia_smi_exits_2(tmp_path):
    import subprocess
    import sys

    r = subprocess.run(  # noqa: S603 — the script under test, with a fake nvidia-smi
        [sys.executable, str(SCRIPTS / "gpu_monitor.py"), "--seconds", "1"],
        capture_output=True,
        text=True,
        env={"PATH": str(tmp_path)},
        timeout=30,
    )
    assert r.returncode == 2 and "nvidia-smi not found" in r.stderr
