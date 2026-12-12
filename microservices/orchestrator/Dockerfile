
FROM python:3.14-slim

WORKDIR /app

# Install only Researcher dependencies
COPY microservices/orchestrator/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only required source code
COPY microservices/shared/ ./microservices/shared/
COPY microservices/orchestrator/ ./microservices/orchestrator/

ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "microservices.orchestrator.api:app", "--host", "0.0.0.0", "--port", "8000"]
