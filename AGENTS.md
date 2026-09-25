# 🤖 AGENTS.md — Repository Guidelines for AI Agents

This file contains strict instructions and conventions for all AI coding agents (Antigravity, Claude Code, Cursor, Codex, etc.) working on the `marketplace-Backend` repository.

---

## 🛠 1. Architecture & Tech Stack
- **Backend Framework**: FastAPI (Python 3.12).
- **Package Manager**: `uv` (do NOT use `pip` or `poetry` directly).
- **Database**: PostgreSQL (Asyncpg + SQLAlchemy 2.0).
- **Database Migrations**: Alembic.
- **Infrastructure**: Google Cloud Platform (Cloud Run, Cloud SQL, Firebase Storage).

---

## ⛔ 2. Strict Guidelines

### 2.1. Docker & Project Structure
- **Dockerfile Updates**: Whenever adding new top-level directories, configuration files, or tools (e.g., Alembic migrations), ensure they are explicitly copied in `Dockerfile` (e.g., `COPY app /workspace/app`, `COPY alembic /workspace/alembic`, `COPY alembic.ini /workspace/alembic.ini`).
- **Dependencies**: Manage dependencies only via `uv add <package>` or by updating `pyproject.toml` and running `uv sync`.

### 2.2. Database & Migrations
- **Schema Management**: NEVER use `Base.metadata.create_all()` for production databases. All schema updates MUST be version-controlled via Alembic migrations.
- **Alembic Command Execution**: When running Alembic in Cloud Run Jobs or Docker containers, always specify the explicit configuration path:
  ```bash
  alembic -c /workspace/alembic.ini upgrade head
  ```
- **Asynchronous Execution**: Ensure all database queries use SQLAlchemy's `AsyncSession` pattern.

### 2.3. Verification Before Claiming Success
- **No Unverified Assumptions**: Never declare a task complete, a bug fixed, or a deployment working without running fresh verification commands (e.g., `pytest`, `curl`, or inspecting GCP Cloud Logging outputs).
- **Inspect Error Logs First**: When a failure occurs, fetch and read the complete error trace before attempting any fix.

---

## 🚀 3. GCP Deployment Commands & Defaults

When working with Google Cloud resources, use the following project defaults:
- **Project ID**: `marketplace-auth-a9e6b`
- **Region**: `us-central1`
- **Cloud SQL Instance**: `marketplace-auth-a9e6b:us-central1:marketplace-db`
- **Build Container Image**:
  ```bash
  gcloud builds submit --tag gcr.io/marketplace-auth-a9e6b/marketplace-backend --project marketplace-auth-a9e6b
  ```
- **Execute Database Migrations Job**:
  ```bash
  gcloud run jobs execute migrate-db --region us-central1 --project marketplace-auth-a9e6b --wait
  ```

---

## 🧪 4. Testing & Quality Assurance
- Run local unit and integration tests before committing:
  ```bash
  uv run pytest
  ```
- Preserve existing docstrings, API contracts, and type annotations across changes.
