"""Offline tests for the bounded Appwrite read-only REST adapter."""
import io
import json
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "appwrite_readonly.py"
spec = importlib.util.spec_from_file_location("appwrite_readonly", MODULE)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class FakeResponse:
    status = 200
    headers = {"X-Appwrite-Response-Format": "2.7.2"}

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size=-1):
        return self.payload[:size]


class FakeOpener:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        if self.error:
            raise self.error
        return self.response


def test_project_inspection_uses_only_get_and_redacts_secret_fields():
    opener = FakeOpener(FakeResponse(json.dumps({
        "$id": "fixture-project",
        "name": "Fixture",
        "apiKey": "must-not-leak",
        "nested": {"access_token": "also-secret", "enabled": True},
    }).encode()))
    result = adapter.inspect_project(
        endpoint="https://us-east-1.cloud.appwrite.io/v1",
        project_id="fixture-project",
        api_key="injected-test-key",
        opener=opener,
    )
    assert opener.request.method == "GET"
    assert opener.request.full_url == "https://us-east-1.cloud.appwrite.io/v1/project"
    assert opener.request.get_header("X-appwrite-key") == "injected-test-key"
    assert opener.timeout == 10
    assert result["project"]["apiKey"] == "[REDACTED]"
    assert result["project"]["nested"]["access_token"] == "[REDACTED]"
    assert result["read_only"] is True
    assert result["mutation_performed"] is False
    assert "injected-test-key" not in repr(result)


def test_http_is_loopback_only():
    opener = FakeOpener(FakeResponse(b'{"$id":"p"}'))
    adapter.inspect_project(
        endpoint="http://127.0.0.1:8080/v1",
        project_id="p",
        api_key="fixture",
        opener=opener,
    )
    try:
        adapter.inspect_project(
            endpoint="http://remote.example/v1",
            project_id="p",
            api_key="fixture",
            opener=opener,
        )
    except ValueError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("remote HTTP endpoint was accepted")


def test_endpoint_userinfo_query_and_fragment_are_rejected():
    for endpoint in (
        "https://user:pass@appwrite.example/v1",
        "https://us-east-1.cloud.appwrite.io/v1?key=hidden",
        "https://us-east-1.cloud.appwrite.io/v1#fragment",
    ):
        try:
            adapter.inspect_project(endpoint=endpoint, project_id="p", api_key="fixture", opener=FakeOpener())
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe endpoint accepted: {endpoint}")


def test_invalid_inputs_and_timeout_are_rejected():
    for kwargs in (
        {"project_id": "", "api_key": "fixture", "timeout": 10},
        {"project_id": "p", "api_key": "", "timeout": 10},
        {"project_id": "p", "api_key": "fixture", "timeout": 0},
        {"project_id": "p", "api_key": "fixture", "timeout": 31},
    ):
        try:
            adapter.inspect_project(endpoint="https://us-east-1.cloud.appwrite.io/v1", opener=FakeOpener(), **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid input was accepted")


def test_header_injection_and_invalid_endpoint_port_are_rejected():
    for kwargs in (
        {"project_id": "project" + chr(10) + "X-Evil: yes", "api_key": "fixture"},
        {"project_id": "p", "api_key": "fixture" + chr(13) + chr(10) + "X-Evil: yes"},
    ):
        try:
            adapter.inspect_project(
                endpoint="https://us-east-1.cloud.appwrite.io/v1",
                opener=FakeOpener(),
                **kwargs,
            )
        except ValueError:
            pass
        else:
            raise AssertionError("header-injection input was accepted")
    try:
        adapter.inspect_project(
            endpoint="https://us-east-1.cloud.appwrite.io:invalid/v1",
            project_id="p",
            api_key="fixture",
            opener=FakeOpener(),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("invalid endpoint port was accepted")


def test_oversized_and_non_json_responses_fail_closed():
    for payload in (b"x" * (adapter._MAX_RESPONSE_BYTES + 1), b"not-json"):
        try:
            adapter.inspect_project(
                endpoint="https://us-east-1.cloud.appwrite.io/v1",
                project_id="p",
                api_key="fixture",
                opener=FakeOpener(FakeResponse(payload)),
            )
        except adapter.AppwriteReadOnlyError:
            pass
        else:
            raise AssertionError("unsafe response was accepted")


def test_redirect_or_provider_error_is_not_followed_or_echoed():
    from urllib.error import HTTPError

    error = HTTPError("https://us-east-1.cloud.appwrite.io/v1/project", 302, "redirect", {}, io.BytesIO(b"secret body"))
    try:
        adapter.inspect_project(
            endpoint="https://us-east-1.cloud.appwrite.io/v1",
            project_id="p",
            api_key="fixture",
            opener=FakeOpener(error=error),
        )
    except adapter.AppwriteReadOnlyError as exc:
        assert "302" in str(exc)
        assert "secret body" not in str(exc)
    else:
        raise AssertionError("redirect response was accepted")
