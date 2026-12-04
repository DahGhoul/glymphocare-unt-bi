# Multi-stage build: React/Vite SPA + FastAPI Backend (Render / Docker)
FROM node:22-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY etl /app/etl
COPY database /app/database
COPY sample_csvs /app/sample_csvs
COPY --from=frontend-build /frontend/dist /app/frontend/dist

ENV PYTHONPATH=/app:/app/backend
ENV PORT=10000
EXPOSE 10000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
