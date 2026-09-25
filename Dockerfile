FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Set working directory
WORKDIR /workspace

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies (without installing the project package itself)
RUN uv sync --frozen --no-install-project

# Copy application code and alembic files
COPY app /workspace/app
COPY alembic /workspace/alembic
COPY alembic.ini /workspace/alembic.ini
COPY Caddyfile /workspace/Caddyfile

# Set PATH to use the virtual environment binaries
ENV PATH="/workspace/.venv/bin:$PATH"

# Run the FastAPI app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
