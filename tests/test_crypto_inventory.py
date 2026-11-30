"""Offline tests for the read-only cryptographic reference inventory."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "crypto_inventory.py"
spec = importlib.util.spec_from_file_location("crypto_inventory", MODULE)
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


def test_finds_pqc_and_classical_references_without_line_content(tmp_path):
    (tmp_path / "config.yml").write_text("kem: ML-KEM-768\nsignature: ML-DSA-65\nlegacy: RSA-2048\n")
    report = ci.build_inventory(tmp_path, ["config.yml"], "abc123")
    assert report["coverage"]["status"] == "complete"
    assert {item["algorithm_or_protocol"] for item in report["findings"]} == {"ML-KEM", "ML-DSA", "RSA"}
    assert all("line_content" not in item for item in report["findings"])


def test_excludes_private_key_paths_and_key_files(tmp_path):
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "settings.yml").write_text("RSA-4096")
    (tmp_path / "server.key").write_text("RSA-4096")
    report = ci.build_inventory(tmp_path, ["private/settings.yml", "server.key"])
    assert report["findings"] == []
    assert report["coverage"]["paths_skipped"] == 2
    assert report["coverage"]["status"] == "partial"


def test_skips_binary_extensions_and_reports_partial_coverage(tmp_path):
    (tmp_path / "image.bin").write_bytes(b"RSA-4096")
    report = ci.build_inventory(tmp_path, ["image.bin"])
    assert report["findings"] == []
    assert report["skipped_paths"][0]["reason"] == "non-text-extension"
    assert report["coverage"]["status"] == "partial"


def test_does_not_claim_runtime_use_or_security_verdict(tmp_path):
    (tmp_path / "settings.toml").write_text('cipher = "AES-256-GCM"\n')
    report = ci.build_inventory(tmp_path, ["settings.toml"])
    limitations = " ".join(report["coverage"]["limitations"])
    assert "do not prove runtime use" in limitations
    assert "does not assess algorithm safety" in limitations


def test_unsafe_paths_are_skipped(tmp_path):
    report = ci.build_inventory(tmp_path, ["../outside.yml"])
    assert report["skipped_paths"][0]["reason"] == "unsafe-path"
    assert report["coverage"]["status"] == "partial"


def test_excludes_credential_files_and_private_key_names(tmp_path):
    (tmp_path / "credentials.yml").write_text("RSA-4096")
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "id_ed25519").write_text("Ed25519")
    report = ci.build_inventory(tmp_path, ["credentials.yml", "keys/id_ed25519"])
    assert report["findings"] == []
    assert report["coverage"]["paths_skipped"] == 2
    assert all(item["reason"] == "sensitive-path-excluded" for item in report["skipped_paths"])


def test_rejects_paths_beneath_symlink_directories(tmp_path):
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    outside.mkdir()
    (outside / "config.yml").write_text("RSA-4096")
    (tmp_path / "alias").symlink_to(outside, target_is_directory=True)
    report = ci.build_inventory(tmp_path, ["alias/config.yml"])
    assert report["findings"] == []
    assert report["skipped_paths"][0]["reason"] == "symlink-component"
