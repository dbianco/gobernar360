# The web application, already built, and the proxy in front of everything: a single origin, with
# HTTPS. Its context is the repository (docker-compose.prod.yml).
FROM node:22-bookworm-slim AS build

WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts
COPY frontend ./
RUN npm run build


FROM caddy:2-alpine

COPY deploy/web/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
# Nobody has to be root to use the ports 80 and 443 (see `sysctls` in docker-compose.prod.yml), and
# with the permission the image gives the program it would not start without privileges.
RUN setcap -r /usr/bin/caddy \
    && addgroup -g 10001 web \
    && adduser -u 10001 -G web -D -H web \
    && chown -R web:web /data /config

USER web
EXPOSE 80 443
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=4 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://localhost:8081/"]
