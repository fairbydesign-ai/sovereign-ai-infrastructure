# SPDX-License-Identifier: Apache-2.0
# Optional container path. The base image is pinned by digest (python:3.11.9-slim-bookworm).
FROM python@sha256:d7b6a37ac99f6b70421289ab39653d5afa3442dbf8da38fe9da1faed005561d8
LABEL org.opencontainers.image.title="FairByDesign Sovereign AI Infrastructure - Developer Preview" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.source="https://github.com/fairbydesign-ai/sovereign-ai-infrastructure"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 sovai && mkdir /data && chown sovai:sovai /data
WORKDIR /app
COPY sovereign_ai/ /app/sovereign_ai/
USER sovai
VOLUME ["/data"]
EXPOSE 8765
# Inside the container the server must listen on all container interfaces; compose.yaml publishes the
# port on 127.0.0.1 only, and the app still rejects any Host header other than localhost/127.0.0.1.
CMD ["python", "-m", "sovereign_ai", "serve", "--host", "0.0.0.0", "--port", "8765", "--data-dir", "/data", "--container"]
