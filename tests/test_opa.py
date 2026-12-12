"""OPA JSON and HTTP boundary without a live policy service."""
import httpx
import pytest
from pipeline import opa


@pytest.mark.parametrize('result,offline,expected', [
    (True, False, True), (False, True, False), (None, True, True), (None, False, False),
    ('false', True, False), (1, True, False), ({'allow': True}, True, False),
    ([], True, False)])
def test_grants_require_boolean_true(monkeypatch, result, offline, expected):
    monkeypatch.setattr(opa, 'query', lambda *args: result)
    assert opa.allowed('test', {}, offline=offline) is expected


@pytest.mark.parametrize('status,body', [(503, '{}'), (200, '{bad'),
                                         (200, '[]'), (200, '{}')])
def test_http_or_invalid_json_has_no_verdict(monkeypatch, status, body):
    response = httpx.Response(status, text=body,
                              request=httpx.Request('POST', 'http://opa.invalid'))
    monkeypatch.setattr(opa.httpx, 'post', lambda *a, **kw: response)
    assert opa.query('returnguard/governance/decision', {}) is None


def test_transport_failure_has_no_verdict(monkeypatch):
    def fail(*args, **kw):
        raise httpx.ConnectError('unavailable')
    monkeypatch.setattr(opa.httpx, 'post', fail)
    assert opa.query('returnguard/governance/decision', {}) is None


def test_query_passes_exact_input_and_timeout(monkeypatch):
    def post(url, *, json, timeout):
        assert url.endswith('/v1/data/returnguard/governance/decision')
        assert json == {'input': {'risk': 0}} and timeout == 5
        return httpx.Response(200, json={'result': {'route': 'escalate', 'reasons': []}},
                              request=httpx.Request('POST', url))
    monkeypatch.setattr(opa.httpx, 'post', post)
    assert opa.query('returnguard/governance/decision', {'risk': 0})['route'] == 'escalate'
