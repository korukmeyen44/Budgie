import io
from types import SimpleNamespace

import pytest
from PIL import Image
from fastapi import HTTPException

from budgie import ocr
from test_app import client, signup


def picture(size=(100, 150)):
    output = io.BytesIO()
    Image.new('RGB', size, 'white').save(output, 'PNG')
    return output.getvalue()


def result():
    return SimpleNamespace(json={'res': {
        'rec_texts': ['TOPLAM 250,50', 'ÖRNEK MARKET', '02.11.2026'],
        'rec_scores': [.95, .98, .97],
        'rec_boxes': [[10, 90, 95, 110], [10, 10, 90, 30], [10, 40, 90, 60]],
    }})


def test_paddle_adapter_preserves_turkish_confidence_and_spatial_lines():
    data = ocr.normalize([result()])
    assert data['text'] == 'ÖRNEK MARKET\n02.11.2026\nTOPLAM 250,50'
    line = data['blocks'][0]['paragraphs'][0]['lines'][0]
    assert line['confidence'] == 98
    assert line['bbox'] == dict(x0=10, y0=10, x1=90, y1=30)


def test_authenticated_ocr_does_not_save_a_receipt_or_expense(client, monkeypatch):
    class Engine:
        def predict(self, pixels):
            assert pixels.shape == (150, 100, 3)
            return [result()]
    monkeypatch.setenv('OCR_ENABLED', 'true')
    monkeypatch.setattr(ocr, 'get_engine', lambda: Engine())
    file = {'file': ('fiş.png', picture(), 'image/png')}
    assert client.post('/ocr/recognize', files=file).status_code == 401
    headers = signup(client)
    response = client.post('/ocr/recognize', headers=headers, files=file)
    assert response.status_code == 200, response.text
    assert response.json()['engine'] == 'PaddleOCR'
    assert client.get('/reports', headers=headers).json()['count'] == 0
    assert client.get('/transactions', headers=headers).json()['total'] == 0


def test_ocr_upload_limits_and_validation(client, monkeypatch):
    monkeypatch.setenv('OCR_ENABLED', 'true')
    headers = signup(client)
    for content in (b'not an image', picture((2600, 2600))):
        response = client.post('/ocr/recognize', headers=headers, files={'file': ('fake.png', content, 'image/png')})
        assert response.status_code == 422
    response = client.post('/ocr/recognize', headers=headers, files={'file': ('big.png', b'x' * (8*1024*1024+1), 'image/png')})
    assert response.status_code == 413


def test_ocr_busy_disabled_and_engine_failure(monkeypatch):
    monkeypatch.setenv('OCR_ENABLED', 'false')
    with pytest.raises(HTTPException) as error:
        ocr.recognize(picture())
    assert error.value.status_code == 503
    monkeypatch.setenv('OCR_ENABLED', 'true')
    with ocr._lock:
        with pytest.raises(HTTPException) as error:
            ocr.recognize(picture())
        assert error.value.status_code == 429
    def fail():
        raise RuntimeError('model path must not leak')
    monkeypatch.setattr(ocr, 'get_engine', fail)
    with pytest.raises(HTTPException) as error:
        ocr.recognize(picture())
    assert error.value.status_code == 503
    assert 'model path' not in error.value.detail
    assert not ocr._lock.locked()


def test_ocr_rate_limit_is_per_user(client, monkeypatch):
    monkeypatch.setattr(ocr, 'recognize', lambda _: ocr.normalize([result()]))
    first = signup(client)
    second = signup(client, 'other@example.test')
    file = {'file': ('receipt.png', picture(), 'image/png')}
    for _ in range(12):
        assert client.post('/ocr/recognize', headers=first, files=file).status_code == 200
    assert client.post('/ocr/recognize', headers=first, files=file).status_code == 429
    assert client.post('/ocr/recognize', headers=second, files=file).status_code == 200
