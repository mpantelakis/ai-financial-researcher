FROM python:3.14-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    && curl -fsSL https://deb.nodesource.com/setup_24.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY microservices/auditor/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY microservices/shared/ ./microservices/shared/
COPY microservices/tools/ ./microservices/tools/
COPY microservices/auditor/ ./microservices/auditor/

ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "microservices.auditor.api:app", "--host", "0.0.0.0", "--port", "8000"]
