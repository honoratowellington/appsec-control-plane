# Pin by digest before distribution (see SECURITY.md).
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY pyproject.toml ./
COPY src ./src
COPY alembic.ini ./
COPY migrations ./migrations
RUN pip install --no-cache-dir . && useradd --uid 10001 --no-create-home acp
USER 10001
EXPOSE 8000
CMD ["uvicorn", "acp.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
