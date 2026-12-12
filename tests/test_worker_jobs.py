"""Run the actual review job with controlled persistence, graph and queue adapters."""
import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def job(monkeypatch):
    from pipeline import settings
    monkeypatch.setattr(settings, 'get_settings', lambda: SimpleNamespace(
        database_url='postgresql://test:test@127.0.0.1:1/test'))
    from pipeline import jobs
    execute, event, enqueue = AsyncMock(), AsyncMock(), AsyncMock()
    status = {'value': 'in_review'}
    async def fetchval(sql, params=None):
        return status['value'] if sql.startswith('SELECT status') else 1
    monkeypatch.setattr(jobs.db, 'get_review_context', AsyncMock(return_value={
        'status': 'pending', 'category': 'clothes'}))
    monkeypatch.setattr(jobs.db, 'fetchval', AsyncMock(side_effect=fetchval))
    monkeypatch.setattr(jobs.db, 'execute', execute)
    monkeypatch.setattr(jobs.db, 'current_automation_level', AsyncMock(return_value=('auto', False)))
    monkeypatch.setattr(jobs.db, 'add_event', event)
    monkeypatch.setattr(jobs.db, 'fetchall', AsyncMock(return_value=[]))
    monkeypatch.setattr(jobs, 'publish_event', AsyncMock())
    monkeypatch.setattr(jobs, 'flush', lambda: None)
    graph = AsyncMock(return_value={'final': {'route': 'escalate'}})
    monkeypatch.setitem(sys.modules, 'pipeline.graph', SimpleNamespace(run_pipeline=graph))
    monkeypatch.delenv('RG_PIPELINE_FORCE_ERROR', raising=False)
    return SimpleNamespace(j=jobs, graph=graph, status=status, execute=execute,
                           event=event, enqueue=enqueue, ctx={'redis': SimpleNamespace(enqueue_job=enqueue)})


def run(job):
    return asyncio.run(job.j.review_return(job.ctx, 'r1'))


def test_success_emits_start_and_end(job):
    assert run(job)['route'] == 'escalate'
    assert [c.args[4] for c in job.event.call_args_list] == ['pipeline_start', 'pipeline_end']
    job.enqueue.assert_not_awaited()


def test_graph_error_releases_and_requeues(job):
    job.graph.side_effect = RuntimeError('graph failed')
    assert run(job)['retry_scheduled']
    job.enqueue.assert_awaited_once_with('review_return', 'r1', _defer_by=5)
    assert any("status='pending'" in c.args[0] for c in job.execute.call_args_list)


def test_claimed_setup_failure_is_recovered(job):
    job.j.db.current_automation_level.side_effect = RuntimeError('flags failed')
    assert run(job)['retry_scheduled']
    job.graph.assert_not_awaited()


def test_event_failure_does_not_strand_claim(job):
    job.event.side_effect = RuntimeError('event failed')
    assert run(job)['retry_scheduled']
    job.enqueue.assert_awaited_once()


@pytest.mark.parametrize('status', ['approved', 'escalated', 'refunded', 'info_requested'])
def test_post_decision_failure_never_retries_or_overwrites(job, status):
    job.status['value'] = status
    job.j.db.fetchall.side_effect = RuntimeError('end event lookup failed')
    assert run(job)['post_finalization_error']
    job.enqueue.assert_not_awaited()
    assert not any('dead_letter' in c.args[0] or "status='escalated'" in c.args[0]
                   or "status='pending'" in c.args[0] for c in job.execute.call_args_list)


def test_third_graph_failure_goes_to_dead_letter(job):
    job.j.db.fetchval.side_effect = [3, 'in_review']
    job.graph.side_effect = RuntimeError('graph failed')
    assert run(job)['dead_letter']
    assert any('INSERT INTO dead_letter' in c.args[0] for c in job.execute.call_args_list)
    job.enqueue.assert_not_awaited()


def test_attempt_beyond_cap_never_runs_graph(job):
    job.j.db.fetchval.side_effect = [4, 'in_review']
    assert run(job)['dead_letter']
    job.graph.assert_not_awaited()


def test_duplicate_claim_has_no_effects(job):
    job.j.db.fetchval.side_effect = [None]
    assert run(job)['skipped'] == 'claimed by another run'
    job.graph.assert_not_awaited()
    job.execute.assert_not_awaited()
