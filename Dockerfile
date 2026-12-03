# Meertraps-build: frontend bouwen, dan Python-backend die de statische bestanden serveert.
FROM node:22-slim AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=web /app/frontend/dist frontend/dist
RUN useradd -r -m boer && mkdir -p /app/.data/raw /app/data && chown -R boer /app/.data /app/data
USER boer
WORKDIR /app/backend
EXPOSE 8000
CMD ["uvicorn", "boerderijbrein.api:app", "--host", "0.0.0.0", "--port", "8000"]
