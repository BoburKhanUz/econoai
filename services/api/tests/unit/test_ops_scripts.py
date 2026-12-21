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


@pytest.mark.parametrize("name", ["backup", "backup_check", "bench_llm", "smoke_test", "warm_cache"])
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
