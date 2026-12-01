
# ============================================================
# STAGE 1 — BUILD REACT FRONTEND
# ============================================================

FROM node:22-bookworm-slim AS frontend-builder

WORKDIR /app/frontend

COPY frontend/package*.json ./

RUN npm install

COPY frontend/ ./

ARG VITE_DISCORD_CLIENT_ID
ARG VITE_BINGO_V2_ENABLED=false
ENV VITE_BINGO_V2_ENABLED=${VITE_BINGO_V2_ENABLED}

ENV VITE_DISCORD_CLIENT_ID=${VITE_DISCORD_CLIENT_ID}

RUN test -n "$VITE_DISCORD_CLIENT_ID"

RUN npm run build


# ============================================================
# STAGE 2 — PYTHON BACKEND
# ============================================================

FROM python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONUNBUFFERED=1

ENV PYTHONDONTWRITEBYTECODE=1

ENV PORT=10000


# ============================================================
# INSTALL BACKEND DEPENDENCIES
# ============================================================

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt

RUN pip install --no-cache-dir \
    -r backend/requirements.txt


# ============================================================
# COPY APPLICATION FILES
# ============================================================

COPY backend/ ./backend/

COPY --from=frontend-builder \
    /app/frontend/dist \
    ./frontend/dist


# ============================================================
# RUN AS NON-ROOT USER
# ============================================================

RUN useradd --create-home activity

USER activity


# ============================================================
# START ACTIVITY WEB SERVICE
# ============================================================

EXPOSE 10000

CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
