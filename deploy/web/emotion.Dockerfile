# Emotion inference service. The model is NOT part of the image: mount it read-only.
FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app OMP_NUM_THREADS=1
# Versions match services/relay-runtime/uv.lock.
RUN pip install --no-cache-dir "numpy==2.4.6" "onnxruntime==1.32.0" "pydantic==2.14.4" "websockets==15.0.1"
COPY services/relay-runtime/src /app
USER 65534:65534
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=60s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
CMD ["python", "-m", "relay_runtime.emotion.web_service"]
