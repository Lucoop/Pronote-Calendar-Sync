FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=Europe/Paris
ARG PRONOTEPY_COMMIT=""
RUN if [ -n "$PRONOTEPY_COMMIT" ]; then \
        echo "$PRONOTEPY_COMMIT" | grep -Eq '^[0-9a-f]{40}$' && \
        apt-get update && apt-get install -y --no-install-recommends git ca-certificates && \
        pip install --no-cache-dir "pronotepy @ git+https://github.com/bain3/pronotepy.git@$PRONOTEPY_COMMIT" tzdata && \
        apt-get purge -y git && rm -rf /var/lib/apt/lists/*; \
    else pip install --no-cache-dir pronotepy==2.15.7 tzdata; fi
COPY src /app/src
USER 1000:1000
CMD ["python","-m","src.main","serve"]
