FROM python:3.11-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Python deps
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Kopira citav backend
COPY backend/ ./

# Radni direktorij za logove
RUN mkdir -p /app/logs

EXPOSE 8000

# Podrazumijevani command - moze biti override-ovan iz docker-compose
CMD ["python", "-m", "uvicorn", "node.main:app", "--host", "0.0.0.0", "--port", "8000"]
