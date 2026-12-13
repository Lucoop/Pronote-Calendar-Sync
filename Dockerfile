FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=Europe/Paris
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY cloche /app/cloche
COPY web /app/web
USER 1000:1000
CMD ["python", "-m", "cloche", "serve"]
