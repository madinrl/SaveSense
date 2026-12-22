# The slim Python runtime provides SQLite and the standard-library HTTP server.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SAVESENSE_OCR_DIR=/opt/savesense-ocr
RUN groupadd -g 10001 savesense && useradd -u 10001 -g savesense -M savesense \
    && install -d -o savesense -g savesense /app/data
COPY requirements-ocr.txt setup_ocr.py setup_semantic.py ./
COPY savesense/ savesense/
ARG WITH_OCR=0
RUN if [ "$WITH_OCR" = 1 ]; then \
        python -m pip install --no-cache-dir -r requirements-ocr.txt && python setup_ocr.py; \
    fi
COPY *.py ./
COPY static/ static/
USER 10001:10001
RUN python -c "import server"
VOLUME ["/app/data"]
HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8765/api/health',timeout=3).close()"]
CMD ["python", "server.py", "--container"]
