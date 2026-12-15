FROM node:22-bookworm-slim

ENV NODE_ENV=production PORT=8080 WORK_DIR=/tmp
WORKDIR /srv
# Python 3 for Python items (sandbox.py is prepended to every Python job).
RUN apt-get update && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
COPY package.json server.js harness.js harness.py sandbox.py ./

# Run as an unprivileged user. Compose adds the rest of the sandbox:
# internal-only network, read-only root fs, tmpfs /tmp, cap_drop ALL,
# no-new-privileges, and memory/CPU/PID limits.
USER node
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s CMD node -e "fetch('http://127.0.0.1:8080/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "server.js"]
