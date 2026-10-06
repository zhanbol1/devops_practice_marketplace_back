FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /uvx /bin/

# Set working directory
WORKDIR /workspace

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies (without installing the project package itself)
RUN uv sync --frozen --no-install-project --no-dev

# Copy application code and alembic files
COPY app /workspace/app
COPY alembic /workspace/alembic
COPY alembic.ini /workspace/alembic.ini
COPY Caddyfile /workspace/Caddyfile

# Set PATH to use the virtual environment binaries
ENV PATH="/workspace/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1

# The API does not need root privileges at runtime.
USER 10001:10001

# Run the FastAPI app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
