# Umuganda-Net

Umuganda-Net is a Django 6.1 civic platform for reporting infrastructure and
waste issues in Kigali. Residents submit reports without an account; super
admins and agency staff manage the workflow.

## Setup

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 8001
```

For the JSON API, install the pinned packages:

```powershell
python -m pip install -r requirements.txt
```

The API is available at `http://127.0.0.1:8001/api/v1/`.

For a separate frontend served from `frontend/`:

```powershell
cd frontend
python -m http.server 5500
```

The default CORS origins are `http://127.0.0.1:5500` and
`http://localhost:5500`.

The demo seed script is intentionally ignored by Git. If it exists, run:

```powershell
python manage.py shell -c "exec(open('seed_demo.py', encoding='utf-8').read())"
```

Optional environment variables:

- `SECRET_KEY`
- `DEBUG` (`True` or `False`)
- `ALLOWED_HOSTS` (comma-separated)
- `CORS_ALLOWED_ORIGINS` (comma-separated)
- `SECURE_SSL_REDIRECT`
- `SECURE_HSTS_SECONDS`
- `SECURE_HSTS_INCLUDE_SUBDOMAINS`
- `SECURE_HSTS_PRELOAD`

Copy `.env.example` and set environment variables in your process manager.
The project intentionally has no `.env` loader dependency.

## Roles

| Role | Access |
|---|---|
| Superuser | `/control/`, agency management, all reports, schedules |
| Agency staff | `/agency/`, own agency reports and schedules |
| Anonymous | Landing page, report submission, tracking, public schedules |

Agency staff require a `Profile` linked to an approved agency. Suspending an
agency immediately blocks that agency's existing staff sessions.

## Workflow

```text
Submitted -> Verified -> Dispatched -> Resolved
                         \-> Scheduled -> Collected
```

Infrastructure reports use `Dispatched -> Resolved`. Waste reports use
`Scheduled -> Collected`; scheduling requires a matching active collection
schedule.

## Main URLs

- `/` landing page
- `/report/` submit a report
- `/track/` track a report
- `/schedules/` public collection schedules
- `/accounts/login/` staff login
- `/control/` super-admin dashboard
- `/control/agencies/` agency management
- `/control/reports/` all reports
- `/agency/` agency portal
- `/agency/reports/` agency report queue
- `/agency/schedules/` agency schedules
- `/admin/` Django admin

## Tests

```powershell
python manage.py check
python manage.py test
python manage.py check --deploy
```

Demo reports:

```powershell
python manage.py seed_reports
python manage.py seed_reports --reset
```

## Folder structure

```text
core/       public landing page
accounts/   users, profiles, login rule
agencies/   agencies and categories
dashboard/  super-admin dashboard and report workflow
portal/     agency staff portal
reports/    public reports and status workflow
collection/ collection schedules and report links
templates/  shared layout and error pages
static/     CSS and JavaScript
```

## Intentional limitations

- No DRF API
- No SMS or email notifications
- No Kinyarwanda localization
- No PostGIS
