"""CPU-only PaddleOCR; one lazy model instance and one inference per process."""
import io
import logging
import math
import os
import threading
import warnings
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)
_lock = threading.Lock()
_engine = None


def get_engine():
    global _engine
    if _engine is None:
        if os.name == 'nt':
            cache_dir = Path(__file__).resolve().parents[2] / '.local' / 'paddle-models'
            os.environ.setdefault('PADDLE_PDX_CACHE_HOME', str(cache_dir))
        os.environ.setdefault('PADDLE_PDX_MODEL_SOURCE', 'BOS')
        os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK', 'True')
        from paddleocr import PaddleOCR
        _engine = PaddleOCR(
            device='cpu',
            text_detection_model_name='PP-OCRv5_mobile_det',
            text_recognition_model_name='latin_PP-OCRv5_mobile_rec',
            use_doc_orientation_classify=False, use_doc_unwarping=False,
            use_textline_orientation=False, enable_mkldnn=False, cpu_threads=2,
        )
    return _engine


def normalize(results):
    """Convert Paddle line boxes/scores into the existing receipt parser contract."""
    lines, length = [], 0
    for result in results:
        data = result.json['res']
        for text, score, box in zip(data['rec_texts'], data['rec_scores'], data['rec_boxes']):
            text = str(text).strip()
            score = float(score)
            coords = [float(n) for n in box]
            if not text or not math.isfinite(score) or not all(math.isfinite(n) for n in coords):
                continue
            if len(lines) >= 1000 or length + len(text) + 1 > 20000:
                raise HTTPException(422, 'Fişte çok fazla metin var. Yalnızca fişi kırpıp tekrar deneyin.')
            length += len(text) + 1
            lines.append({'text': text, 'confidence': round(max(0, min(1, score)) * 100, 2),
                          'bbox': dict(zip(('x0', 'y0', 'x1', 'y1'), coords))})
    lines.sort(key=lambda line: (line['bbox']['y0'], line['bbox']['x0']))
    return {'engine': 'PaddleOCR', 'model': 'latin_PP-OCRv5_mobile_rec',
            'text': '\n'.join(line['text'] for line in lines),
            'confidence': round(sum(line['confidence'] for line in lines) / len(lines), 2) if lines else 0,
            'blocks': [{'paragraphs': [{'lines': lines}]}]}


def recognize(content):
    if os.environ.get('OCR_ENABLED', 'true').lower() != 'true':
        raise HTTPException(503, 'Fiş okuma bu sunucuda etkin değil.')
    if not _lock.acquire(blocking=False):
        raise HTTPException(429, 'OCR şu anda başka bir fişi okuyor. Biraz sonra tekrar deneyin.')
    try:
        if not content or len(content) > 8 * 1024 * 1024:
            raise HTTPException(413, 'Fiş en fazla 8 MB olabilir.')
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(content)) as source:
                    if source.format not in ('JPEG', 'PNG', 'WEBP'):
                        raise ValueError('format')
                    if source.width * source.height > 6_500_000 or min(source.size) < 32:
                        raise ValueError('dimensions')
                    image = ImageOps.exif_transpose(source).convert('RGB')
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise HTTPException(422, 'Geçerli JPEG/PNG/WebP kullanın (en fazla 6,5 megapiksel).') from None
        import numpy as np
        pixels = np.asarray(image)[:, :, ::-1].copy()  # Paddle ndarray input uses OpenCV BGR.
        return normalize(get_engine().predict(pixels))
    except HTTPException:
        raise
    except Exception:
        logger.exception('PaddleOCR initialization/inference failed')
        raise HTTPException(503, 'OCR çalıştırılamadı. Sunucu model kurulumunu kontrol edin ve tekrar deneyin.') from None
    finally:
        _lock.release()


if __name__ == '__main__':
    with _lock:
        get_engine()
    print('PaddleOCR Türkçe/Latin CPU modelleri hazır.')
