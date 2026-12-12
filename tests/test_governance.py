"""Actual gate and effects with controlled DB, audit and policy adapters."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def gate(monkeypatch):
    from pipeline import settings
    monkeypatch.setattr(settings, 'get_settings', lambda: SimpleNamespace(
        database_url='postgresql://test:test@127.0.0.1:1/test'))
    from pipeline import governance as g
    flags = dict(automation_level='auto', kill_switch=False, qa_sample_pct=0,
                 tau_risk=0.3, tau_conf=0.8)
    scopes = {'global': flags.copy(), 'clothes': flags.copy()}
    async def fetch(sql, params=None):
        return deepcopy(scopes.get((params or {}).get('s', 'global')))
    monkeypatch.setattr(g.db, 'fetchrow', fetch)
    execute, audit, record, event = AsyncMock(), AsyncMock(return_value='a'*64), AsyncMock(), AsyncMock()
    monkeypatch.setattr(g.db, 'execute', execute)
    monkeypatch.setattr(g.audit, 'append', audit)
    monkeypatch.setattr(g, 'record_local_agent', record)
    monkeypatch.setattr(g.RunCtx, 'emit', event)
    seen = []
    verdict = {'route': 'auto_approve', 'reasons': ['eligible']}
    def query(path, doc):
        seen.append(doc)
        return verdict
    monkeypatch.setattr(g.opa, 'query', query)
    state = dict(return_id='r1', graph_run_id='g1', automation_level='auto',
                 category='clothes', data_quality={'ok': True}, policy={}, critic={},
                 decision={'decision': 'approve', 'risk': 0.0, 'confidence': 0.95})
    return SimpleNamespace(g=g, scopes=scopes, state=state, seen=seen, verdict=verdict,
                           execute=execute, audit=audit, record=record)


def run(gate):
    return asyncio.run(gate.g.run(gate.state))['final']


def test_zero_risk_preserved_and_approval_effects(gate):
    final = run(gate)
    assert final['risk'] == 0.0 and final['auto']
    assert gate.seen[0]['risk'] == 0.0
    assert "status='approved'" in gate.execute.call_args_list[0].args[0]
    assert gate.audit.call_args.kwargs['action'] == 'auto_approve'


@pytest.mark.parametrize('scope', ['global', 'clothes'])
def test_either_kill_switch_blocks_approval(gate, scope):
    gate.scopes[scope]['kill_switch'] = True
    final = run(gate)
    assert final['route'] == 'escalate' and final['kill_switch']
    assert gate.audit.call_args.kwargs['action'] == 'escalate'


def test_missing_global_flags_fail_closed(gate):
    del gate.scopes['global']
    assert run(gate)['route'] == 'escalate'


@pytest.mark.parametrize('verdict', [None, True, [], 'approve', {},
    {'route': 'refund', 'reasons': []}, {'route': 'auto_approve', 'reasons': 'ok'},
    {'route': 'auto_approve', 'reasons': [1]}, {'route': 'auto_approve'}])
def test_malformed_policy_verdict_escalates(gate, monkeypatch, verdict):
    monkeypatch.setattr(gate.g.opa, 'query', lambda *args: verdict)
    final = run(gate)
    assert final['route'] == 'escalate' and final['policy_engine'] == 'fallback'


@pytest.mark.parametrize('key,value', [('risk', None), ('risk', float('nan')),
    ('risk', -0.1), ('risk', 1.1), ('risk', False), ('confidence', float('inf')),
    ('confidence', 'bad'), ('confidence', None)])
def test_invalid_decision_numbers_escalate(gate, key, value):
    gate.state['decision'][key] = value
    assert run(gate)['route'] == 'escalate'


@pytest.mark.parametrize('patch', [{'data_quality': {}}, {'data_quality': {'ok': 'false'}},
    {'decision': {'decision': 'deny', 'risk': 0, 'confidence': 1}},
    {'policy': {'high_value_flag': True}}, {'critic': {'veto': True}}])
def test_auto_verdict_cannot_override_hard_stops(gate, patch):
    gate.state.update(patch)
    assert run(gate)['route'] == 'escalate'


def test_escalation_verdict_is_preserved(gate):
    gate.verdict.update(route='escalate', reasons=['human review'])
    assert run(gate)['reason'] == 'human review'


def test_category_override_and_global_kill_shared_with_job(gate):
    gate.scopes['global']['kill_switch'] = True
    assert asyncio.run(gate.g.db.current_automation_level('clothes')) == ('auto', True)


def test_assist_qa_sample_records_sample(gate, monkeypatch):
    gate.scopes['clothes'].update(automation_level='assist', qa_sample_pct=100)
    monkeypatch.setattr(gate.g.random, 'random', lambda: 0.1)
    assert run(gate)['qa_sample']
    assert any('INSERT INTO agreement_samples' in c.args[0] for c in gate.execute.call_args_list)
