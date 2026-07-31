FROM node:22-alpine AS frontend-build

WORKDIR /frontend
COPY codebase/frontend/package.json codebase/frontend/package-lock.json ./
RUN npm ci
COPY codebase/frontend ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VLEARN_DATABASE_PATH=/app/codebase/storage/vlearn.db \
    VLEARN_STORAGE_DIR=/app/codebase/storage

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY codebase ./codebase
COPY --from=frontend-build /frontend/dist ./codebase/frontend/dist
COPY data/vlearn-pack/slides ./data/vlearn-pack/slides

RUN addgroup --system vlearn && adduser --system --ingroup vlearn vlearn \
    && mkdir -p /app/codebase/storage \
    && chown -R vlearn:vlearn /app/codebase/storage

USER vlearn

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"

CMD ["uvicorn", "codebase.backend.app:app", "--host", "0.0.0.0", "--port", "8000"]
