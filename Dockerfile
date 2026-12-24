FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates libreoffice-writer fontconfig fonts-liberation && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# Put your DevLys 010 font file in fonts/ before building, so page layout is checked in the real font.
COPY fonts/ /usr/local/share/fonts/desk/
RUN fc-cache -f
COPY app/ app/
COPY --from=web /web/dist web/dist
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
RUN useradd -m desk && mkdir /data && chown desk /data
# Attach a permanent disk at /data, or everything is lost on each restart.
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD ["python", "-c", "import os,urllib.request as u; u.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT','8000')}/healthz\", timeout=4)"]
# One process only: the hourly clock and the work queue live inside it.
# Starts as root only to hand the data disk to the "desk" user, then runs as that user.
CMD ["sh", "-c", "chown desk:desk /data && export HOME=/home/desk && exec setpriv --reuid=desk --regid=desk --init-groups uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
