FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=Europe/Paris
RUN pip install --no-cache-dir pronotepy==2.15.7 tzdata
COPY src /app/src
USER 1000:1000
CMD ["python","-m","src.main","serve"]
