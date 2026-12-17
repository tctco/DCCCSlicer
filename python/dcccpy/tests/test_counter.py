import json

import dcccpy.counter as counter


def test_reporting_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("DCCCPY_USAGE_REPORTING", raising=False)
    calls = []
    monkeypatch.setattr(counter, "urlopen", lambda *args, **kwargs: calls.append(args))

    counter.report_usage("centiloid")

    assert calls == []


def test_reporting_sends_only_fixed_api_name(monkeypatch):
    monkeypatch.setenv("DCCCPY_USAGE_REPORTING", "1")
    monkeypatch.setenv("DCCCPY_USAGE_ENDPOINT", "https://mock.example/usage")

    calls = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout):
        calls.append((request, timeout))
        return FakeResponse()

    monkeypatch.setattr(counter, "urlopen", fake_urlopen)

    counter.report_usage("centiloid")

    assert len(calls) == 1
    request, timeout = calls[0]
    assert request.full_url == "https://mock.example/usage"
    assert request.get_method() == "POST"
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data) == {"api_name": "centiloid"}
    assert timeout == counter._USAGE_TIMEOUT_SECONDS


def test_unknown_api_name_is_ignored(monkeypatch):
    monkeypatch.setenv("DCCCPY_USAGE_REPORTING", "1")
    calls = []
    monkeypatch.setattr(counter, "urlopen", lambda *args, **kwargs: calls.append(args))

    counter.report_usage("/some/private/file.nii.gz")

    assert calls == []


def test_network_failure_does_not_escape(monkeypatch):
    monkeypatch.setenv("DCCCPY_USAGE_REPORTING", "1")

    def failing_urlopen(*args, **kwargs):
        raise OSError("mock network failure")

    monkeypatch.setattr(counter, "urlopen", failing_urlopen)

    counter.report_usage("centiloid")


def test_unhashable_api_name_is_ignored(monkeypatch):
    monkeypatch.setenv("DCCCPY_USAGE_REPORTING", "1")
    calls = []
    monkeypatch.setattr(counter, "urlopen", lambda *args, **kwargs: calls.append(args))

    counter.report_usage(["centiloid"])

    assert calls == []


def test_http_endpoint_is_rejected(monkeypatch):
    monkeypatch.setenv("DCCCPY_USAGE_REPORTING", "1")
    monkeypatch.setenv("DCCCPY_USAGE_ENDPOINT", "http://mock.example/usage")
    calls = []
    monkeypatch.setattr(counter, "urlopen", lambda *args, **kwargs: calls.append(args))

    counter.report_usage("centiloid")

    assert calls == []


def test_https_endpoint_without_hostname_is_rejected(monkeypatch):
    monkeypatch.setenv("DCCCPY_USAGE_REPORTING", "1")
    monkeypatch.setenv("DCCCPY_USAGE_ENDPOINT", "https:///usage")
    calls = []
    monkeypatch.setattr(counter, "urlopen", lambda *args, **kwargs: calls.append(args))

    counter.report_usage("centiloid")

    assert calls == []


def test_endpoint_with_credentials_is_rejected(monkeypatch):
    monkeypatch.setenv("DCCCPY_USAGE_REPORTING", "1")
    monkeypatch.setenv(
        "DCCCPY_USAGE_ENDPOINT",
        "https://user:password@mock.example/usage",
    )
    calls = []
    monkeypatch.setattr(counter, "urlopen", lambda *args, **kwargs: calls.append(args))

    counter.report_usage("centiloid")

    assert calls == []


def test_malformed_endpoint_is_rejected(monkeypatch):
    monkeypatch.setenv("DCCCPY_USAGE_REPORTING", "1")
    monkeypatch.setenv("DCCCPY_USAGE_ENDPOINT", "https://[invalid/usage")
    calls = []
    monkeypatch.setattr(counter, "urlopen", lambda *args, **kwargs: calls.append(args))

    counter.report_usage("centiloid")

    assert calls == []
