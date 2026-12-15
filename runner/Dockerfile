FROM node:22-bookworm-slim AS base

ENV NODE_ENV=production PORT=8080 WORK_DIR=/tmp
WORKDIR /srv
# Python 3 for Python items (sandbox.py is prepended to every Python job).
RUN apt-get update && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
COPY package.json server.js harness.js harness.py sandbox.py ./
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s CMD node -e "fetch('http://127.0.0.1:8080/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

# Hosted (docker build --target hosted), for platforms such as Fly.io that run each
# container in its own VM and can't put it on an internal-only network. The
# entrypoint starts as root only to firewall all outgoing connections (replies to the
# API's requests still flow), then drops to the unprivileged user with no
# capabilities and no-new-privileges before starting the server. See docs/DEPLOYMENT.md.
FROM base AS hosted
RUN apt-get update && apt-get install -y --no-install-recommends iptables \
    && rm -rf /var/lib/apt/lists/*
COPY hosted-entrypoint.sh /usr/local/bin/hosted-entrypoint.sh
RUN chmod 0755 /usr/local/bin/hosted-entrypoint.sh
ENTRYPOINT ["/usr/local/bin/hosted-entrypoint.sh"]
CMD ["node", "server.js"]

# Default (docker compose): run as an unprivileged user. Compose adds the rest of the
# sandbox: internal-only network, read-only root fs, tmpfs /tmp, cap_drop ALL,
# no-new-privileges, and memory/CPU/PID limits.
FROM base AS default
USER node
CMD ["node", "server.js"]
