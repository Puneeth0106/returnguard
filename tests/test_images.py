import asyncio
import io

import pytest
from fastapi import HTTPException
from PIL import Image

from app.services import images


def picture(fmt='PNG', mode='RGB', size=(12, 10)):
    out = io.BytesIO()
    image = Image.new(mode, size)
    exif = Image.Exif()
    exif[0x010E] = 'private camera note'
    image.save(out, format=fmt, exif=exif)
    return out.getvalue()


@pytest.mark.parametrize('fmt,mode', [('PNG', 'RGBA'), ('JPEG', 'RGB'), ('WEBP', 'RGB'), ('GIF', 'P'), ('PNG', 'L')])
def test_supported_images_are_clean_jpeg(fmt, mode):
    clean, mime = images.clean_image(picture(fmt, mode) + b'trailing payload')
    assert mime == 'image/jpeg'
    with Image.open(io.BytesIO(clean)) as image:
        assert image.format == 'JPEG'
        assert image.size == (12, 10)
        assert not image.getexif()
        assert image.mode in ('RGB', 'L')
    assert b'trailing payload' not in clean
    assert b'private camera note' not in clean


@pytest.mark.parametrize('payload,status', [(b'', 400), (b'hello', 415), (b'GIF89a', 400)])
def test_invalid_upload(payload, status):
    with pytest.raises(HTTPException) as exc:
        images.clean_image(payload)
    assert exc.value.status_code == status
    assert exc.value.detail in ('empty upload', 'unsupported or unrecognised image format', 'unreadable image')


def test_encoded_size_limit(monkeypatch):
    monkeypatch.setattr(images, 'MAX_BYTES', 4)
    with pytest.raises(HTTPException) as exc:
        images.clean_image(b'12345')
    assert exc.value.status_code == 413


def test_pixel_limit_before_decode(monkeypatch):
    monkeypatch.setattr(images, 'MAX_PIXELS', 100, raising=False)
    def no_decode(*args, **kwargs):
        pytest.fail('oversized image must be rejected before decoding')
    raw = picture(size=(11, 10))
    monkeypatch.setattr(Image.Image, 'load', no_decode)
    with pytest.raises(HTTPException) as exc:
        images.clean_image(raw)
    assert exc.value.status_code == 413


def test_pixel_boundary_is_accepted(monkeypatch):
    monkeypatch.setattr(images, 'MAX_PIXELS', 120, raising=False)
    assert images.clean_image(picture())[1] == 'image/jpeg'


def test_pillow_bomb_warning_rejected(monkeypatch):
    raw = picture()
    monkeypatch.setattr(Image, 'MAX_IMAGE_PIXELS', 100)
    with pytest.raises(HTTPException) as exc:
        images.clean_image(raw)
    assert exc.value.status_code == 413


def test_pillow_bomb_error_rejected(monkeypatch):
    raw = picture()
    monkeypatch.setattr(Image, 'MAX_IMAGE_PIXELS', 50)
    with pytest.raises(HTTPException) as exc:
        images.clean_image(raw)
    assert exc.value.status_code == 413


class Upload:
    def __init__(self, data):
        self.data = data
        self.position = 0
        self.read_sizes = []
        self.closed = False

    async def read(self, size=-1):
        assert size > 0, 'unbounded read'
        self.read_sizes.append(size)
        chunk = self.data[self.position:self.position + size]
        self.position += len(chunk)
        return chunk

    async def close(self):
        self.closed = True


@pytest.mark.parametrize('length', [0, 1, 16, 17, 100])
def test_reader_stops_at_limit_plus_one(monkeypatch, length):
    monkeypatch.setattr(images, 'MAX_BYTES', 16)
    upload = Upload(b'x' * length)
    if length > 16:
        with pytest.raises(HTTPException) as exc:
            asyncio.run(images.read_upload(upload))
        assert exc.value.status_code == 413
    else:
        assert asyncio.run(images.read_upload(upload)) == b'x' * length
    assert upload.position <= 17
    assert upload.closed
    assert max(upload.read_sizes) <= 17


def test_reader_closes_on_io_error():
    class Broken(Upload):
        async def read(self, size=-1):
            raise OSError('test failure')
    upload = Broken(b'')
    with pytest.raises(OSError):
        asyncio.run(images.read_upload(upload))
    assert upload.closed
