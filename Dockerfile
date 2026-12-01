FROM ghcr.io/astral-sh/uv:0.11.23 AS uv
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_LINK_MODE=copy
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
ENV PATH="/app/backend/.venv/bin:$PATH" PYTHONPATH=/app
COPY backend/ /app/backend/
COPY face_recognition/ /app/face_recognition/
COPY scripts/railway_start.py /app/scripts/railway_start.py
RUN python /app/face_recognition/download_models.py \
    && DJANGO_DEBUG=true DJANGO_SECRET_KEY=build-only-no-runtime-access \
       DATABASE_URL='' python manage.py collectstatic --noinput
RUN groupadd --gid 10001 pixel && useradd --uid 10001 --gid pixel --no-create-home pixel \
    && mkdir -p /app/backend/.local && chown -R pixel:pixel /app/backend/.local
# The launcher fixes ownership of the mounted directory, then drops privileges
# before starting Django, migrations or any worker.
CMD ["python", "/app/scripts/railway_start.py"]
