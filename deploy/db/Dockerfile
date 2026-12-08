# PostgreSQL with PostGIS, from the official image: it runs on amd64 and on arm64, which
# postgis/postgis does not.
FROM postgres:16-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-16-postgis-3 \
    && rm -rf /var/lib/apt/lists/*
