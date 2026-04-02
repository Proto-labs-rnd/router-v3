FROM python:3.11-slim

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir .

EXPOSE 8905
CMD ["uvicorn", "router_v3.api:app", "--host", "0.0.0.0", "--port", "8905"]
