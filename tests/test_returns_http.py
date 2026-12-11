"""Real multipart/router/image path, isolated database and external adapters."""
import hashlib
import io
import threading
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app import settings
from app.services import images


@pytest.fixture
def api(monkeypatch):
    # Engine construction only; dependencies below prevent database connections.
    monkeypatch.setattr(settings, 'get_settings', lambda: SimpleNamespace(
        database_url='postgresql+psycopg://test:test@127.0.0.1:1/test'))
    from app.db import get_session
    from app.models import Return, ReturnPhoto
    from app.ratelimit import limiter
    from app.routers import returns
    from app.security import Principal, current_user

    item = SimpleNamespace(id=uuid.uuid4(), order_id=uuid.uuid4(),
                           order=SimpleNamespace(user_id='customer-1'),
                           unit_price=Decimal('12.50'), qty=2)
    session = SimpleNamespace(execute=AsyncMock(), add=lambda x: added.append(x), commit=AsyncMock())
    session.execute.side_effect = [SimpleNamespace(scalar_one_or_none=lambda: item),
                                   SimpleNamespace(scalar_one_or_none=lambda: None)]
    added, stored = [], []
    monkeypatch.setattr(returns.storage, 'put_bytes', lambda *args: stored.append(args))
    enqueue = AsyncMock()
    monkeypatch.setattr(returns, 'enqueue_review', enqueue)
    monkeypatch.setattr(returns.mail, 'send', lambda *args: None)
    monkeypatch.setattr(limiter, 'enabled', False)
    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(returns.router)
    app.dependency_overrides[current_user] = lambda: Principal(
        sub='test', email='customer@example.invalid', name='Customer', user_id='customer-1')
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, session=session, item=item, added=added,
                              stored=stored, enqueue=enqueue, returns=returns,
                              Return=Return, ReturnPhoto=ReturnPhoto)


def png(size=(12, 10)):
    out = io.BytesIO()
    Image.new('RGB', size).save(out, format='PNG')
    return out.getvalue()


def submit(api, raw, **data):
    return api.client.post('/returns', data={
        'order_item_id': str(api.item.id), 'reason_code': 'damaged', **data},
        files={'photo': ('untrusted.exe', raw, 'application/octet-stream')})


def test_valid_photo_records_clean_bytes_and_outbox(api):
    response = submit(api, png() + b'trailing data')
    assert response.status_code == 201, response.text
    assert Decimal(response.json()['amount']) == Decimal('25.00')
    assert response.json()['status'] == 'pending'
    key, raw, mime = api.stored[0]
    assert key.endswith('.jpg') and mime == 'image/jpeg'
    with Image.open(io.BytesIO(raw)) as image:
        assert image.format == 'JPEG'
    assert b'trailing data' not in raw
    photo = next(row for row in api.added if isinstance(row, api.ReturnPhoto))
    record = next(row for row in api.added if isinstance(row, api.Return))
    assert photo.bytes == len(raw)
    assert photo.sha256 == hashlib.sha256(raw).hexdigest()
    assert str(record.id) == response.json()['id']
    assert any(getattr(row, 'topic', None) == 'return.submitted' for row in api.added)
    api.session.commit.assert_awaited_once()
    api.enqueue.assert_awaited_once_with(str(record.id))


@pytest.mark.parametrize('raw,status', [(b'', 400), (b'not an image', 415), (b'GIF89a', 400)])
def test_bad_photo_has_no_writes(api, raw, status):
    assert submit(api, raw).status_code == status
    assert not api.stored and not api.added
    api.session.commit.assert_not_awaited()
    api.enqueue.assert_not_awaited()


def test_encoded_oversize_has_no_writes(api, monkeypatch):
    monkeypatch.setattr(images, 'MAX_BYTES', 16)
    assert submit(api, b'x' * 17).status_code == 413
    assert not api.stored and not api.added
    api.session.commit.assert_not_awaited()


def test_pixel_oversize_has_no_writes(api, monkeypatch):
    monkeypatch.setattr(images, 'MAX_PIXELS', 100)
    assert submit(api, png()).status_code == 413
    assert not api.stored and not api.added
    api.session.commit.assert_not_awaited()


def test_unknown_reason_precedes_image_processing(api):
    assert submit(api, png(), reason_code='other').status_code == 422
    api.session.execute.assert_not_awaited()
    assert not api.stored


def test_other_customer_item_is_hidden(api):
    api.item.order.user_id = 'someone-else'
    assert submit(api, png()).status_code == 404
    assert not api.stored and not api.added


def test_duplicate_return_is_rejected(api):
    api.session.execute.side_effect = [SimpleNamespace(scalar_one_or_none=lambda: api.item),
                                       SimpleNamespace(scalar_one_or_none=lambda: object())]
    assert submit(api, png()).status_code == 409
    assert not api.stored and not api.added


def test_decode_runs_off_event_loop(api, monkeypatch):
    original = api.returns.clean_image
    threads = {}
    reader = api.returns.read_upload
    async def tracked_read(photo):
        threads['loop'] = threading.get_ident()
        return await reader(photo)
    def tracked_decode(raw):
        threads['decode'] = threading.get_ident()
        return original(raw)
    monkeypatch.setattr(api.returns, 'read_upload', tracked_read)
    monkeypatch.setattr(api.returns, 'clean_image', tracked_decode)
    assert submit(api, png()).status_code == 201
    assert threads['loop'] != threads['decode']
