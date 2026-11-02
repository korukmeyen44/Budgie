FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements*.txt ./
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements-ocr.txt && useradd --create-home budgie
COPY backend/ /app/
COPY scripts/check_release.py /app/check_release.py
USER budgie
EXPOSE 10000
CMD ["sh", "-c", "python check_release.py && uvicorn budgie.app:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-access-log"]
