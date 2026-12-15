# Build context: repository root (see docker-compose.yml), so the image can
# include the ml/ pipeline that /admin/retrain runs.

# The API never executes learner code: it sends it to the sandboxed runner
# service (runner/). It only needs the shared test harness.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ML_DIR=/code/ml \
    ML_ARTIFACTS_DIR=/code/ml/artifacts \
    GRADER_BACKEND=runner \
    HARNESS_PATH=/code/runner/harness.js

WORKDIR /code

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Training-only dependencies (pandas, matplotlib, seaborn, pyyaml) for
# POST /admin/retrain. Build with --build-arg INSTALL_TRAINING_DEPS=false to
# get a smaller inference-only image.
ARG INSTALL_TRAINING_DEPS=true
COPY ml/requirements.txt ./ml-requirements.txt
RUN if [ "$INSTALL_TRAINING_DEPS" = "true" ]; then pip install --no-cache-dir -r ml-requirements.txt; fi

COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic ./alembic
COPY backend/app ./app
COPY backend/scripts ./scripts
COPY backend/content ./content
COPY runner/harness.js runner/harness.py runner/sandbox.py ./runner/
COPY ml/train.py ml/train_config.yaml ml/evaluation.py ml/temporal.py ml/registry.py ./ml/
COPY backend/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh && mkdir -p /code/ml/artifacts/plots \
    && useradd --create-home --uid 10001 app && chown -R app /code
USER app

EXPOSE 8000

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
