# Riverside High — Student Information System

> **Project status: not finished.** This is an active work-in-progress. Expect ongoing improvements, feature additions, and bug fixes. Some workflows may be incomplete or change between releases. Back up any data before upgrading.

A Django application for managing students, class sections, grades, attendance, announcements, timetables, and a student portal. The UI uses Tailwind CSS via [django-tailwind](https://django-tailwind.readthedocs.io/).

**Full user and feature documentation:** see **[docs/SYSTEM_GUIDE.md](docs/SYSTEM_GUIDE.md)** (roles, workflows, grades, attendance, analytics, URLs, troubleshooting).

## Requirements

- Python 3.12 or newer
- Node.js (for building Tailwind CSS when you change `theme/static_src/`)

## Local setup

1. Create and activate a virtual environment, then install dependencies:

   ```bash
   python -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Configure environment variables (optional in development):

   ```bash
   cp .env.example .env
   ```

   For a stable `SECRET_KEY` across local restarts, generate one and add it to `.env`:

   ```bash
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```

3. Apply migrations and load demo data:

   ```bash
   python manage.py migrate
   python manage.py seed_school
   ```

   If the app returns **500** and the log mentions **`no such table: django_session`**, the database has not been migrated yet—run **`python manage.py migrate`** again (this creates Django’s session table and all app tables).

4. Run the development server:

   ```bash
   python manage.py runserver
   ```

   Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/). Demo accounts from the seed command are printed in the terminal (for example `admin` / `admin123`; change passwords before any real deployment).

## Tailwind CSS

After editing `theme/static_src/src/styles.css`, rebuild the compiled bundle:

```bash
python manage.py tailwind build
```

For active development with live rebuilds, use `python manage.py tailwind start` in a separate terminal.

## Tests and checks

```bash
python manage.py check
python manage.py test school analytics
```

With `DJANGO_DEBUG=false` and production-oriented variables set, validate deployment settings:

```bash
export DJANGO_DEBUG=false
export DJANGO_SECRET_KEY="$(python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())")"
export DJANGO_ALLOWED_HOSTS=your.domain
export DJANGO_CSRF_TRUSTED_ORIGINS=https://your.domain
python manage.py check --deploy
```

## Production notes

- Set `DJANGO_DEBUG=false` and a strong `DJANGO_SECRET_KEY`.
- Set `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` to your real hostnames and HTTPS origins.
- Serve the app behind HTTPS; enable `DJANGO_USE_PROXY_SSL_HEADER=true` when a reverse proxy terminates TLS.
- Run `python manage.py collectstatic` and configure your web server to serve `STATIC_ROOT` and `MEDIA_ROOT` (or object storage for uploads).
- Use a production-grade database (PostgreSQL, etc.) instead of SQLite when handling real data.

## License

Proprietary / internal use unless you attach a separate license.

## Project status

This project is **not finished**. It is under active development and will receive further improvements, additional features, and debugging. Treat it as a work-in-progress: workflows may change, some UI flows may be incomplete, and not all reported issues are resolved yet. Contributions and issue reports are welcome.
