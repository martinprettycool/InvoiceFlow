FROM python:3.15.1-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /uvx /bin/

WORKDIR /app

ENV UV_PYTHON_DOWNLOADS=0
ENV PYTHONUNBUFFERED=1
ENV PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock README.md ./

RUN uv sync --locked --no-dev --no-install-project

COPY . .

RUN uv sync --locked --no-dev --no-editable

RUN useradd --create-home --uid 10001 invoiceflow

USER invoiceflow

EXPOSE 8000

CMD ["uvicorn", "invoiceflow.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
