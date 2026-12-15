"""Real OPA executable, HTTP API and worker client, with no provider calls."""
import os
import socket
import subprocess
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
CLEAN = dict(kill_switch=False, dq_ok=True, dq_reason='', proposed='approve',
             high_value=False, critic_veto=False, risk=0.0, confidence=0.95,
             tau_risk=0.3, tau_conf=0.8, automation_level='auto')


@pytest.fixture(scope='module')
def policy_server(tmp_path_factory):
    executable = os.getenv('RG_TEST_OPA')
    if not executable:
        pytest.skip('Set RG_TEST_OPA to a verified OPA 1.20.1 executable')
    subprocess.run([executable, 'test', str(ROOT / 'infra/opa')], check=True)
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    log = tmp_path_factory.mktemp('opa') / 'server.log'
    with log.open('w') as output:
        process = subprocess.Popen([executable, 'run', '--server', '--addr',
            f'127.0.0.1:{port}', '--log-level=error', str(ROOT / 'infra/opa')],
            stdout=output, stderr=subprocess.STDOUT)
        try:
            for _ in range(100):
                if process.poll() is not None:
                    pytest.fail(log.read_text())
                try:
                    if httpx.get(f'{url}/health', timeout=0.2).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.05)
            else:
                pytest.fail('OPA did not become healthy: ' + log.read_text())
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


@pytest.fixture
def client(policy_server, monkeypatch):
    from pipeline import opa
    monkeypatch.setattr(opa, '_URL', policy_server)
    return opa


def test_real_policy_accepts_clean_zero_risk(client):
    result = client.query('returnguard/governance/decision', CLEAN)
    assert result['route'] == 'auto_approve'
    assert result['reasons'] and all(isinstance(r, str) for r in result['reasons'])


@pytest.mark.parametrize('field', ['kill_switch', 'dq_ok', 'proposed', 'high_value',
    'critic_veto', 'risk', 'confidence', 'tau_risk', 'tau_conf', 'automation_level'])
def test_missing_required_field_escalates(client, field):
    doc = CLEAN.copy()
    del doc[field]
    assert client.query('returnguard/governance/decision', doc)['route'] == 'escalate'


@pytest.mark.parametrize('patch', [
    {'kill_switch': True}, {'dq_ok': False}, {'proposed': 'deny'},
    {'high_value': True}, {'critic_veto': True}, {'automation_level': 'shadow'},
    {'risk': 0.3}, {'confidence': 0.8}, {'risk': -0.1}, {'confidence': 1.1},
    {'tau_risk': 2}, {'tau_conf': -1}, {'dq_ok': 'true'},
    {'confidence': '0.95'}, {'risk': False}, {'kill_switch': None},
    {'high_value': None}, {'critic_veto': None},
])
def test_unsafe_or_malformed_input_escalates(client, patch):
    result = client.query('returnguard/governance/decision', CLEAN | patch)
    assert result['route'] == 'escalate'


def test_live_grants_equal_offline_mirrors(client):
    from pipeline.mcp_client import AGENT_TOOL_GRANTS
    from pipeline.models_config import AGENT_MODEL_GRANTS
    for name, field, grants in [('allow_tool', 'tool', AGENT_TOOL_GRANTS),
                                ('allow_model', 'role', AGENT_MODEL_GRANTS)]:
        options = set().union(*grants.values()) | {'unknown'}
        for agent in list(grants) + ['unknown']:
            for value in options:
                assert client.allowed(f'returnguard/authz/{name}',
                    {'agent': agent, field: value}, offline=False) == (
                        value in grants.get(agent, set()))


def test_real_http_unreachable_fails_closed(client, monkeypatch):
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        # A bound socket that never listens deterministically refuses connections.
        monkeypatch.setattr(client, '_URL', f'http://127.0.0.1:{s.getsockname()[1]}')
        assert client.query('returnguard/governance/decision', CLEAN) is None
        assert client.allowed('returnguard/authz/allow_tool',
                              {'agent': 'unknown', 'tool': 'flag_ring'}, offline=False) is False
