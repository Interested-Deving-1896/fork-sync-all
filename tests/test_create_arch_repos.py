"""Regression tests for SHA-256 defaults in independent architecture repo creation."""
import importlib.util
from pathlib import Path
import subprocess
import unittest
import sys
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "create_arch_repos", ROOT / "scripts" / "create-arch-repos.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class TestArchitectureRepositoryObjectFormat(unittest.TestCase):
    def test_new_architecture_repositories_request_sha256(self):
        completed = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        missing = subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="HTTP 404: Not Found")
        created = subprocess.CompletedProcess(
            args=[], returncode=0, stdout='{"id": 1}', stderr=""
        )
        verified = subprocess.CompletedProcess(
            args=[], returncode=0, stdout='{"hash_algorithm": "sha256"}', stderr=""
        )
        with patch.object(
            MODULE.subprocess, "run",
            side_effect=[missing, created, verified, completed]
        ) as run:
            with patch.object(MODULE.time, "sleep"):
                assert MODULE.create_repo(
                    name="debian-linux-amd64-trixie",
                    description="Debian architecture test",
                    homepage="https://example.invalid/upstream",
                    topics=["debian", "amd64"],
                )

        create_command = run.call_args_list[1].args[0]
        assert create_command[:6] == [
            "gh", "api", "--hostname", "github.com", "--method", "POST",
        ]
        assert f"orgs/{MODULE.ORG}/repos" in create_command
        assert "-f" in create_command
        assert "hash_algorithm=sha256" in create_command
        assert "private=false" in create_command
        assert "auto_init=false" in create_command



    def test_existing_architecture_repository_must_be_sha256(self):
        existing = subprocess.CompletedProcess(args=[], returncode=0, stdout="repo", stderr="")
        wrong_format = subprocess.CompletedProcess(
            args=[], returncode=0, stdout='{"hash_algorithm": "sha1"}', stderr=""
        )
        with patch.object(
            MODULE.subprocess, "run", side_effect=[existing, wrong_format]
        ) as run:
            assert not MODULE.create_repo(
                name="debian-linux-amd64-trixie",
                description="Debian architecture test",
                homepage="",
                topics=["debian", "amd64"],
            )
        assert len(run.call_args_list) == 2
        assert run.call_args_list[1].args[0][-1] == (
            f"repos/{MODULE.ORG}/debian-linux-amd64-trixie/hash-algorithm"
        )


    def test_existing_architecture_repository_with_sha256_is_accepted(self):
        existing = subprocess.CompletedProcess(args=[], returncode=0, stdout="repo", stderr="")
        verified = subprocess.CompletedProcess(
            args=[], returncode=0, stdout='{"hash_algorithm": "sha256"}', stderr=""
        )
        topics = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        with patch.object(
            MODULE.subprocess, "run", side_effect=[existing, verified, topics]
        ) as run:
            with patch.object(MODULE.time, "sleep"):
                assert MODULE.create_repo(
                    name="debian-linux-amd64-trixie",
                    description="Debian architecture test",
                    homepage="",
                    topics=["debian", "amd64"],
                )
        assert len(run.call_args_list) == 2


    def test_unknown_created_architecture_repository_format_fails_closed(self):
        missing = subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="HTTP 404: Not Found")
        created = subprocess.CompletedProcess(args=[], returncode=0, stdout='{"id": 1}', stderr="")
        unknown = subprocess.CompletedProcess(args=[], returncode=0, stdout='{"hash_algorithm": "unknown"}', stderr="")
        with patch.object(
            MODULE.subprocess, "run", side_effect=[missing, created, unknown]
        ):
            assert not MODULE.create_repo(
                name="debian-linux-amd64-trixie",
                description="Debian architecture test",
                homepage="",
                topics=["debian", "amd64"],
            )
