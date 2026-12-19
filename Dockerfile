FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY src ./src
COPY docs ./docs
COPY tests ./tests
RUN uv sync --frozen

EXPOSE 8000

CMD ["uv", "run", "--frozen", "uvicorn", "boatrace_api.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
