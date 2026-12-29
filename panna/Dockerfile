FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY panna panna
COPY mock_sarvam mock_sarvam
COPY static static

RUN useradd --create-home reader && mkdir /data && chown reader /data
USER reader
VOLUME /data
ENV HOST=0.0.0.0 PORT=8000 PANNA_DATA_DIR=/data PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]
CMD ["python", "-m", "panna"]
