# restic-dashboard: a read-only web dashboard over restic repositories.
#
# restic comes from the official image so its version is pinned in one place; the dashboard is
# Python standard library only, so there is nothing to pip install.
FROM restic/restic:0.20.0 AS restic

FROM python:3.15.3-alpine3.25

COPY --from=restic /usr/bin/restic /usr/local/bin/restic

WORKDIR /app
COPY src/ /app/
COPY selftest.py /app/

# restic keeps its index cache here. World-writable (sticky) so the image also works under
# `docker run --user <uid>`, which is how it reads a repository whose files are 0600.
RUN mkdir -p /cache && chmod 1777 /cache

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    RESTIC_CACHE_DIR=/cache \
    CONFIG=/config/config.json \
    PORT=8080

EXPOSE 8080
CMD ["python", "/app/server.py"]
