# The API in production (docs/production.md, deploy/compose.yml), serving the admin's build too.
# Build context: apps/api, plus the repo's root as the context `repo` (the admin uses packages/*):
#   docker build --build-context repo=. apps/api

# The admin (apps/admin, Vite): only it and the packages it uses, with their slice of the lockfile.
FROM node:26-slim AS admin-base
RUN corepack enable

FROM admin-base AS admin-prune
WORKDIR /repo
COPY --from=repo . .
RUN pnpm dlx turbo@2.5.8 prune admin --docker

FROM admin-base AS admin
WORKDIR /repo
COPY --from=admin-prune /repo/out/json/ .
RUN pnpm install --frozen-lockfile
COPY --from=admin-prune /repo/out/full/ .
RUN pnpm --filter admin build

FROM python:3.15-slim AS build
# arca-client is installed from GitHub (requirements.txt).
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

FROM python:3.15-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod
RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index /wheels/*
RUN useradd --system --uid 10001 --create-home --home-dir /app app
WORKDIR /app
COPY --chown=app:app . .
# Served by Django: WhiteNoise its files, config.views.admin_spa its page (ADMIN_DIST_DIR).
COPY --from=admin /repo/apps/admin/dist /app/admin_dist
USER app
EXPOSE 8000
# collectstatic on start: prod.py needs the server's environment. Then gunicorn, with room for
# ARCA's slow answers. Each worker is a Django process (~100-150 MB): WEB_CONCURRENCY in api.env
# sets how many, 3 by default.
CMD ["sh", "-c", "python manage.py collectstatic --noinput -v0 && exec gunicorn config.wsgi --bind 0.0.0.0:8000 --workers ${WEB_CONCURRENCY:-3} --timeout 60 --access-logfile -"]
