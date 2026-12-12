# Database migrations

Mirai-Q uses Flask-Migrate (Alembic) for schema changes. Never edit the
database schema by hand in staging or production.

## Local workflow

```bash
cd backend
source ../.venv/bin/activate
export FLASK_APP=wsgi:app
export FLASK_ENV=development

# Apply all migrations
flask db upgrade

# After changing ORM models, generate a new revision
flask db migrate -m "describe the change"

# Review the generated file in migrations/versions/ before committing
flask db upgrade
```

`flask db migrate` compares ORM metadata with the database. Always read the
generated revision: autogenerate does not detect every change (for example,
some constraint renames or data migrations). Add data migrations manually.

## Production workflow

1. Back up PostgreSQL and verify the backup can be restored.
2. Run `flask db upgrade` as a controlled deployment step, before starting new
   application workers.
3. Roll out application code that matches the migrated schema.
4. Never run `flask db downgrade` automatically in production; treat it as a
   manual, reviewed operation.

## Rules

- One logical schema change per revision.
- Never edit an already-applied migration; add a new revision instead.
- Keep migrations portable between SQLite (development/tests) and PostgreSQL
  (production). UUID columns use `app.models.base.GUID`, which adapts to both.
- Test both upgrade and downgrade paths locally when a downgrade is required.
