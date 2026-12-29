FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
ENV KOS_VAULT_ROOT=/data PYTHONUNBUFFERED=1
USER 1000:1000
# One process only: the reader runs inside it. The port is reachable only through Caddy.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
