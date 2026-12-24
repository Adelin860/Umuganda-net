# Umuganda-Net Architecture Report

## Audit scope and evidence

This report is based on the repository source as audited on 2026-12-24. It is a
read-only architectural analysis: application code, configuration, migrations,
and database files were not modified.

The audit covered:

- Django settings, URL routing, middleware, WSGI/ASGI entry points
- Every installed app's models, views, forms, services, admin, URLs, templates,
  tests, and migrations
- Shared templates and static CSS/JavaScript
- The current SQLite schema read-only
- Migration state and model/migration drift
- The current test suite and browser-visible behavior

Verification performed:

- `python manage.py check` — no issues
- `python manage.py test` — 74 tests passed
- `python manage.py showmigrations` — all installed migrations applied
- `python manage.py makemigrations --check --dry-run` — `No changes detected`
- Read-only SQLite `PRAGMA table_info`, `foreign_key_list`, and `index_list`
- Browser audit at 360, 390, 768, 1024, 1280, 1440 px and 844x390 landscape

Anything not provable from source or runtime inspection is marked
**Unverified / Unknown**.

---

## 1. Project Overview & Tech Stack

### 1.1 What the project does

Umuganda-Net is a server-rendered Django civic platform for Kigali. It supports:

- Anonymous residents submitting infrastructure or waste reports
- Automatic routing of reports to the agency owning the selected category
- Public report tracking by a generated tracking code
- Super-admin agency approval/rejection/suspension
- Agency staff working only on reports assigned to their own agency
- Agency report workflow transitions
- Waste collection scheduling
- Public collection schedule browsing
- Super-admin analytics and report assignment
- Agency portal analytics and report queue

The README describes the intended roles and workflow, but the source is the
authority: `README.md:1-91`.

### 1.2 Roles

| Role | Source evidence | Effective access |
|---|---|---|
| Anonymous public user | `core/views.py:6-27`, `reports/views.py:10-78`, `collection/views.py:91-119` | Landing, report submission, tracking, public schedules |
| Agency staff | `accounts/models.py:5-31`, `accounts/decorators.py:23-44` | Agency portal, own-agency reports, own-agency schedules |
| Superuser | `accounts/decorators.py:12-21`, `accounts/services.py:6-24` | Dashboard, all reports, agencies, all schedules |
| Django admin user | `config/urls.py:7`, `accounts/admin.py:8-18` | Django admin, subject to Django permissions |

Agency staff are expected to have `is_staff=False`; `create_agency_staff`
explicitly sets this in `accounts/services.py:27-45`.

### 1.3 Tech stack

- Python/Django 6.1.4: `requirements.txt:1`
- Pillow 12.0.0 for `ImageField`: `requirements.txt:2`
- SQLite: `config/settings.py:76-80`
- Server-rendered Django templates: `config/settings.py:58-73`
- Vanilla JavaScript: `static/js/main.js:1-116`
- CSS3, CSS variables, container queries, backdrop-filter: `static/css/main.css:1-31`, `static/css/main.css:1570-1580`
- Leaflet CDN on analytics pages: `portal/templates/portal/home.html:2-4`, `dashboard/templates/dashboard/home.html:2-4`
- Google Fonts CDN for Manrope: `templates/base.html:8-10`
- No Django REST Framework, React, Tailwind, or frontend build system

### 1.4 Separation of concerns

The project is server-rendered:

1. A URL resolves to a function-based view.
2. The view reads/writes models or calls a service.
3. A Django template renders the response.
4. Shared `static/js/main.js` adds progressive interactions.

Business logic is mostly in `services.py`:

- Agency status transitions: `agencies/services.py:5-31`
- Login blocking: `accounts/services.py:6-24`
- Report routing, status transitions, assignment: `reports/services.py:21-119`
- Waste schedule linking: `collection/services.py:11-30`

The architecture is not perfectly separated: portal analytics helpers and
dashboard aggregation logic currently live in views rather than services.

### 1.5 High-level architecture

```mermaid
graph LR
    Browser[Browser]
    Template[Templates + shared base]
    Static[CSS + vanilla JS]
    URL[config.urls + app urls]
    View[Function-based views]
    Form[Django Forms]
    Service[Service functions]
    ORM[Django ORM]
    DB[(SQLite)]
    Media[(media/reports)]

    Browser --> URL
    URL --> View
    View --> Form
    View --> Service
    View --> ORM
    Service --> ORM
    ORM --> DB
    View --> Template
    Template --> Browser
    Static --> Browser
    Browser --> Media
```

Dependency direction is:

```text
core -> agencies/reports
accounts -> agencies (string FK only)
reports -> accounts/agencies
collection -> reports/agencies
portal -> collection/reports/accounts
dashboard -> collection/reports/agencies/accounts
```

This matches the source imports and string FKs. `agencies` does not import
`accounts` directly.

---

## 2. Project Structure

### 2.1 Annotated directory tree

```text
Umuganda-Net/
├── manage.py                    Django CLI entry point
├── requirements.txt             Django 6.1.4 and Pillow
├── README.md                    Setup and feature summary
├── .gitignore                   Ignores venv, db, media, seeds, logs
├── db.sqlite3                   Current SQLite database (ignored)
├── seed_demo.py                 Ignored demo seed script; exists in workspace
├── config/
│   ├── settings.py              Installed apps, middleware, DB, media, auth
│   ├── urls.py                  Global URL include order
│   ├── wsgi.py                  WSGI entry
│   └── asgi.py                  ASGI entry
├── core/
│   ├── views.py                 Public landing context
│   ├── urls.py                  `/`
│   ├── templates/home.html      Actual landing template
│   └── templates/core/home.html  Dead duplicate dashboard template
├── accounts/
│   ├── models.py                Profile OneToOne/FK
│   ├── services.py              Login block rule and staff creation
│   ├── forms.py                 PlatformLoginForm
│   ├── decorators.py            Superadmin/agency staff decorators
│   ├── views.py                 Role redirect
│   ├── urls.py                  Login/logout/redirect
│   ├── admin.py                 User + Profile inline
│   ├── migrations/              Profile migration
│   └── templates/accounts/      Login template
├── agencies/
│   ├── models.py                Agency and Category
│   ├── services.py              Agency status transitions
│   ├── views.py                 Agency management views
│   ├── forms.py                 Agency ModelForm
│   ├── urls.py                  `/control/agencies/...`
│   ├── admin.py                 Agency/category admin
│   ├── migrations/              Agency/category migration
│   └── templates/agencies/      List/create/edit/detail
├── reports/
│   ├── models.py                Report and StatusHistory
│   ├── services.py              Routing, submit, transitions, assign
│   ├── views.py                 Public submit/track/status
│   ├── forms.py                 Report, tracking, status forms
│   ├── urls.py                  `/report/...`, `/track/...`
│   ├── admin.py                 Read-only history inline
│   ├── migrations/              Report/status history migration
│   └── templates/reports/       Submit/done/track/status/not-found
├── collection/
│   ├── models.py                CollectionSchedule/ReportSchedule
│   ├── services.py              Atomic waste scheduling
│   ├── views.py                 Staff and public schedule views
│   ├── forms.py                 Schedule ModelForm
│   ├── urls.py                  `/schedules`, `/agency/schedules`
│   ├── admin.py                 Schedule admin
│   ├── migrations/              Collection migration
│   └── templates/collection/    Public/staff schedule pages
├── portal/
│   ├── views.py                 Agency dashboard/queue/detail
│   ├── forms.py                 Waste-aware status form
│   ├── urls.py                  `/agency/...`
│   ├── templates/portal/        Agency dashboard/queue/detail
│   └── models.py                Empty placeholder; no migration
├── dashboard/
│   ├── views.py                 Super-admin analytics/reports
│   ├── urls.py                  `/control/...`
│   ├── templates/dashboard/     Dashboard/report list/detail
│   └── models.py                Empty placeholder; no migration
├── templates/
│   ├── base.html                Shared role-aware shell
│   ├── 403.html                 Permission denied
│   ├── 404.html                 Not found
│   └── 500.html                 Server error
└── static/
    ├── css/main.css             Tokens, layout, components, breakpoints
    └── js/main.js               Shared IIFE interactions
```

The `venv/` directory is local dependency state and is excluded from source
review. `media/` is ignored but currently contains uploaded report images.

### 2.2 Key file responsibility table

| File | Responsibility | Consumers |
|---|---|---|
| `config/settings.py:27-114` | Installed apps, middleware, DB, templates, static/media, login redirects | Entire project |
| `config/urls.py:6-18` | Global route include order | All apps |
| `templates/base.html:1-285` | Shared shell, role navigation, SVG sprite, messages | Every template |
| `static/css/main.css:1-1888` | Design tokens, responsive layouts, components | Every page |
| `static/js/main.js:1-116` | Menu/dialog/table/report-row/geolocation/copy interactions | Shared pages |
| `accounts/services.py:6-45` | Login rule and staff creation | Login form, decorators, report permissions |
| `agencies/services.py:5-31` | Agency status state machine | Agency views/admin/seed |
| `reports/services.py:21-119` | Tracking code, routing, submit, transitions, assignment | Public report and staff/admin views |
| `collection/services.py:11-30` | Waste schedule validation and atomic status/link | Portal/admin status views |
| `portal/views.py:135-309` | Agency dashboard, queue, details, status updates | Agency staff |
| `dashboard/views.py:28-254` | Super-admin analytics, reports, assignment | Superusers |

---

## 3. Frontend Architecture

### 3.1 Entry points and load order

The frontend is server-rendered. `templates/base.html` is the common entry:

1. `<html>` gets a `js` class in the head.
2. Google Fonts CSS loads.
3. Child templates can add `extra_head` CSS (Leaflet).
4. `static/css/main.css` loads.
5. Child template content is inserted in `{% block content %}`.
6. `static/js/main.js` loads at the bottom of the body.

Evidence: `templates/base.html:1-15`, `templates/base.html:240-285`.

Leaflet pages add their own CDN JS and inline initialization scripts in child
content; because the child content appears before the base script, Leaflet
initializes before `static/js/main.js` runs.

### 3.2 Module system and state

- No ES modules, CommonJS, or global namespace.
- `static/js/main.js` is one IIFE: `static/js/main.js:1-116`.
- State is mostly server-rendered HTML and Django session state.
- The report submission cooldown is stored in `request.session`:
  `reports/views.py:10-31`.
- The browser stores no application state in localStorage or IndexedDB.
- The report form uses DOM field values for geolocation:
  `static/js/main.js:91-107`.
- The tracking code copy button uses `navigator.clipboard`:
  `static/js/main.js:108-114`.
- The staff report lookup posts a code to the existing tracking endpoint:
  `templates/base.html:89-103`.

### 3.3 Frontend services/controllers

There is no frontend framework controller layer. The "controllers" are:

- `static/js/main.js` DOM controller
- Django views as server controllers
- Django templates as server-side view components

### 3.4 Frontend module inventory

| Module | File | Responsibility | Dependencies | Consumers |
|---|---|---|---|---|
| Shared shell | `templates/base.html` | Role-aware nav, messages, SVG sprite, script load | URL names, auth context, static | Every page |
| Design system | `static/css/main.css` | Tokens, components, breakpoints, container queries | CSS variables | Every page |
| Shared behavior | `static/js/main.js` | Menu, dialogs, nav highlight, row keyboard navigation, geolocation, copy | DOM, browser APIs | Shared pages |
| Landing | `core/templates/home.html` | Hero, real preview, ID lookup, KPIs, workflow, categories | `core.views.home` | Public users |
| Public report | `reports/templates/reports/submit.html` | Report form and location button | `ReportForm`, `main.js` | Residents |
| Tracking | `reports/templates/reports/track.html` | Tracking-code form | `TrackingCodeForm` | Residents |
| Status | `reports/templates/reports/status.html` | Report details/history/workflow | `reports.views.status` | Residents |
| Public schedules | `collection/templates/collection/public_schedules.html` | District/day/status filters and cards | `public_schedules` | Public users |
| Agency dashboard | `portal/templates/portal/home.html` | Bento metrics/charts/recent reports/map | `portal.views.home`, Leaflet | Agency staff |
| Agency queue | `portal/templates/portal/report_list.html` | Filtered report queue/cards | `portal.views.report_list` | Agency staff |
| Agency details | `portal/templates/portal/report_detail.html` | Report detail/status form/history | `portal.views.report_detail` | Agency staff |
| Super-admin dashboard | `dashboard/templates/dashboard/home.html` | Analytics tables/map/status counts | `dashboard.views.home`, Leaflet | Superusers |
| Super-admin report list | `dashboard/templates/dashboard/report_list.html` | Report filters and pagination | `dashboard.views.report_list` | Superusers |
| Super-admin detail | `dashboard/templates/dashboard/report_detail.html` | Status/agency assignment/history | `dashboard.views.report_detail` | Superusers |
| Login | `accounts/templates/accounts/login.html` | Username/password form and errors | `PlatformLoginForm` | Staff |

### 3.5 Responsive behavior

- Phone: public bottom nav, staff bottom nav, safe-area padding, report FAB.
- Tablet: staff icon rail.
- Laptop: staff sidebar/top bar.
- Large desktop: wider staff container and persistent report detail layout.
- Container query for dashboard cards: `static/css/main.css:1570-1580`.
- Mobile table-to-card behavior: `static/css/main.css:1852-1925`.
- Reduced motion: `static/css/main.css:689-693`.

---

## 4. Backend Architecture

### 4.1 Entry and routing

`manage.py` sets `DJANGO_SETTINGS_MODULE=config.settings` and delegates to
Django management commands: `manage.py:1-22`.

The WSGI/ASGI entry points are standard:

- `config/wsgi.py`
- `config/asgi.py`

The global URL include order is:

1. `/admin/`
2. `/accounts/`
3. `/control/agencies/`
4. `/control/`
5. `/agency/`
6. reports URLs
7. collection URLs
8. core landing URL

Evidence: `config/urls.py:6-18`.

The core catch-all is last, preventing it from shadowing more specific routes.

### 4.2 Middleware

Standard Django middleware only:

- Security
- Session
- Common
- CSRF
- Authentication
- Messages
- Clickjacking

Evidence: `config/settings.py:46-56`.

No custom middleware is present.

### 4.3 Function-based views

The project uses plain function-based views. Decorators are used for:

- `@superadmin_required`
- `@agency_staff_required`
- `@require_POST`

Evidence: `accounts/decorators.py:12-44`, `agencies/views.py:100-130`,
`portal/views.py:281-309`, `dashboard/views.py:183-254`.

### 4.4 Business logic layer

The service layer is mostly:

- `accounts/services.py`
- `agencies/services.py`
- `reports/services.py`
- `collection/services.py`

Views remain relatively thin except portal/dashboard analytics helpers.

### 4.5 Forms and schemas

There is no REST/DRF schema. Data contracts are Django `forms.Form` and
`forms.ModelForm`:

- `AgencyForm`
- `ReportForm`
- `TrackingCodeForm`
- `StatusForm`
- `ScheduleStatusForm`
- `ScheduleForm`
- `PlatformLoginForm`

Evidence: `agencies/forms.py:6-10`, `reports/forms.py:9-102`,
`portal/forms.py:7-34`, `collection/forms.py:8-29`,
`accounts/forms.py:7-13`.

### 4.6 Endpoint inventory

| Method | Endpoint | Handler | Request | Response | Service |
|---|---|---|---|---|---|
| GET/POST | `/admin/` | Django admin | Admin form/query | Admin HTML/redirect | Django admin |
| GET/POST | `/accounts/login/` | `LoginView` + `PlatformLoginForm` | username/password | Login HTML or redirect | `login_block_reason` |
| POST | `/accounts/logout/` | `LogoutView` | CSRF POST | Redirect | Django auth |
| GET | `/accounts/redirect/` | `redirect_after_login` | optional safe `next` | Role redirect | `login_block_reason` |
| GET | `/control/agencies/` | `agency_list` | status query | Agency list HTML | ORM |
| GET/POST | `/control/agencies/new/` | `agency_create` | AgencyForm | Form HTML or detail redirect | `AgencyForm` |
| GET | `/control/agencies/<pk>/` | `agency_detail` | pk | Detail HTML | ORM |
| GET/POST | `/control/agencies/<pk>/edit/` | `agency_edit` | AgencyForm | Form HTML or detail redirect | `AgencyForm` |
| POST | `/control/agencies/<pk>/approve/` | `agency_approve` | CSRF | Detail redirect | `approve_agency` |
| POST | `/control/agencies/<pk>/reject/` | `agency_reject` | reason | Detail redirect/message | `reject_agency` |
| POST | `/control/agencies/<pk>/suspend/` | `agency_suspend` | CSRF | Detail redirect | `suspend_agency` |
| GET | `/control/` | `dashboard.views.home` | — | Analytics HTML | ORM aggregation |
| GET | `/control/reports/` | `dashboard.views.report_list` | filters/page | Report list HTML | ORM |
| GET | `/control/reports/<pk>/` | `dashboard.views.report_detail` | pk | Detail HTML | ORM |
| POST | `/control/reports/<pk>/status/` | `dashboard.views.report_status` | status/note/schedule | Detail redirect | `change_status`/`schedule_waste_report` |
| POST | `/control/reports/<pk>/assign/` | `dashboard.views.report_assign` | agency id | Detail redirect | `assign_agency` |
| POST | `/control/reports/route-waiting/<agency_pk>/` | `dashboard.views.route_waiting` | agency pk | Report-list redirect | `route_waiting_reports` |
| GET | `/agency/` | `portal.views.home` | range/period | Agency dashboard HTML | ORM + local analytics helpers |
| GET | `/agency/reports/` | `portal.views.report_list` | status/category/page | Queue HTML | ORM |
| GET | `/agency/reports/<pk>/` | `portal.views.report_detail` | pk | Detail HTML | ORM |
| POST | `/agency/reports/<pk>/status/` | `portal.views.report_status` | status/note/schedule | Detail redirect | `change_status`/`schedule_waste_report` |
| GET/POST | `/report/` | `reports.views.submit` | ReportForm + photo | Form HTML or done redirect | `submit_report` |
| GET | `/report/done/<code>/` | `reports.views.done` | code | Done HTML | None |
| GET/POST | `/track/` | `reports.views.track` | TrackingCodeForm | Form HTML or status redirect | ORM lookup on next view |
| GET | `/track/<code>/` | `reports.views.status` | code | Status HTML/404 | ORM |
| GET | `/schedules/` | `collection.views.public_schedules` | district/day/status | Schedule cards HTML | ORM |
| GET | `/agency/schedules/` | `collection.views.schedule_list` | district | Schedule list HTML | ORM |
| GET/POST | `/agency/schedules/new/` | `collection.views.schedule_create` | ScheduleForm | Form HTML or list redirect | ORM |
| GET/POST | `/agency/schedules/<pk>/edit/` | `collection.views.schedule_edit` | ScheduleForm | Form HTML or list redirect | ORM |
| GET | `/` | `core.views.home` | — | Landing HTML | ORM |

Source: `config/urls.py:6-18`, app `urls.py` files.

---

## 5. Database & Data Layer

### 5.1 ORM and database

- Database engine: SQLite
- Database file: `BASE_DIR / db.sqlite3`
- ORM: Django ORM
- No raw SQL in application source
- No API serialization layer
- No database-level stored procedures

Evidence: `config/settings.py:76-80`.

### 5.2 Model inventory

#### `auth_user` (Django built-in)

Used for superusers, agency staff, approval actor, status-change actor.

Key columns: password, last_login, is_superuser, username, first_name,
last_name, email, is_staff, is_active, date_joined.

#### `accounts_profile`

Source: `accounts/models.py:5-31`.

- `id`: BigAutoField
- `user_id`: OneToOne, CASCADE, unique
- `role`: varchar(20), default `agency_staff`
- `agency_id`: nullable FK to agencies_agency, PROTECT
- `phone`: varchar(20), blank

#### `agencies_agency`

Source: `agencies/models.py:5-38`.

- `id`: BigAutoField
- `name`: varchar(100)
- `short_name`: varchar(20), unique
- `email`: varchar(254), blank
- `phone`: varchar(20), blank
- `status`: varchar(10), choices pending/approved/rejected/suspended
- `approved_by_id`: nullable FK to auth_user, SET_NULL
- `approved_at`: datetime nullable
- `rejection_reason`: text
- `created_at`: datetime auto_now_add

#### `agencies_category`

Source: `agencies/models.py:41-58`.

- `name`: varchar(100)
- `kind`: varchar(20), infrastructure/waste
- `agency_id`: FK to Agency, PROTECT
- `description`: text blank

#### `reports_report`

Source: `reports/models.py:5-64`.

- `tracking_code`: varchar(20), unique
- `category_id`: FK to Category, PROTECT
- `description`: text
- `photo`: varchar(100), ImageField
- `latitude`/`longitude`: decimal(9,6), nullable
- `location_text`: varchar(200)
- `district`: varchar(50)
- `reporter_name`: varchar(100)
- `reporter_phone`: varchar(20)
- `agency_id`: nullable FK to Agency, PROTECT
- `status`: varchar(10), choices
- `created_at`, `updated_at`, `resolved_at`

#### `reports_statushistory`

Source: `reports/models.py:67-87`.

- `report_id`: FK to Report, CASCADE
- `from_status`: varchar(10)
- `to_status`: varchar(10)
- `changed_by_id`: nullable FK to auth_user, SET_NULL
- `note`: text
- `created_at`: auto_now_add

#### `collection_collectionschedule`

Source: `collection/models.py:4-30`.

- `agency_id`: FK to Agency, PROTECT
- `district`: varchar(50)
- `weekday`: varchar(3), choices
- `time_window`: varchar(50)
- `notes`: text
- `active`: boolean

#### `collection_reportschedule`

Source: `collection/models.py:33-45`.

- `report_id`: OneToOne to Report, CASCADE, unique
- `schedule_id`: FK to CollectionSchedule, PROTECT

### 5.3 ERD

```mermaid
erDiagram
    AUTH_USER ||--o| ACCOUNTS_PROFILE : "profile"
    AUTH_USER ||--o{ AGENCY : "approved_by"
    AUTH_USER ||--o{ STATUS_HISTORY : "changed_by"
    AGENCY ||--o{ ACCOUNTS_PROFILE : "staff"
    AGENCY ||--o{ CATEGORY : "categories"
    AGENCY ||--o{ REPORT : "reports"
    AGENCY ||--o{ COLLECTION_SCHEDULE : "collection_schedules"
    CATEGORY ||--o{ REPORT : "reports"
    REPORT ||--o{ STATUS_HISTORY : "history"
    REPORT ||--o| REPORT_SCHEDULE : "report_schedule"
    COLLECTION_SCHEDULE ||--o{ REPORT_SCHEDULE : "report_links"

    AUTH_USER {
        integer id PK
        varchar username
        varchar password
        bool is_superuser
        bool is_staff
        bool is_active
    }
    ACCOUNTS_PROFILE {
        bigint id PK
        integer user_id UK
        bigint agency_id FK
        varchar role
        varchar phone
    }
    AGENCY {
        bigint id PK
        varchar short_name UK
        varchar status
        integer approved_by_id FK
        datetime approved_at
    }
    CATEGORY {
        bigint id PK
        bigint agency_id FK
        varchar kind
        varchar name
    }
    REPORT {
        bigint id PK
        varchar tracking_code UK
        bigint category_id FK
        bigint agency_id FK
        varchar status
        decimal latitude
        decimal longitude
        datetime created_at
        datetime resolved_at
    }
    STATUS_HISTORY {
        bigint id PK
        bigint report_id FK
        integer changed_by_id FK
        varchar from_status
        varchar to_status
        datetime created_at
    }
    COLLECTION_SCHEDULE {
        bigint id PK
        bigint agency_id FK
        varchar district
        varchar weekday
        varchar time_window
        bool active
    }
    REPORT_SCHEDULE {
        bigint id PK
        bigint report_id UK
        bigint schedule_id FK
    }
```

### 5.4 Migration history

Applied migrations:

- `accounts/0001_initial.py` — Profile
- `agencies/0001_initial.py` — Agency/Category
- `reports/0001_initial.py` — Report/StatusHistory
- `collection/0001_initial.py` — CollectionSchedule/ReportSchedule

`core`, `dashboard`, and `portal` have no migrations because their models are
empty placeholders.

Migration dependencies:

- accounts depends on agencies and auth
- reports depends on agencies and auth
- collection depends on agencies and reports

Evidence: migration files above.

### 5.5 Migration/schema drift

`python manage.py makemigrations --check --dry-run` returned
`No changes detected`. `showmigrations` showed all application migrations
applied.

Read-only SQLite introspection confirmed:

- All ORM tables exist
- Foreign keys match migration definitions
- Unique indexes exist for `short_name`, `tracking_code`, `user_id`,
  `report_id`
- Foreign-key indexes exist for application relationships

**No model/migration/schema drift was found in the audited state.**

The actual SQLite `PRAGMA table_info` shows `decimal` affinity for latitude and
longitude rather than a visible `(9,6)` type string. Django's migration/model
metadata still declares `DecimalField(max_digits=9, decimal_places=6)`.

---

## 6. End-to-End Data Flows

### 6.1 Anonymous public report submission

```mermaid
sequenceDiagram
    actor Resident
    participant Landing as core/home.html
    participant Submit as reports.views.submit
    participant Form as ReportForm
    participant Service as reports.services.submit_report
    participant Route as reports.services.route_report
    participant ORM as Django ORM
    participant DB as SQLite

    Resident->>Landing: Open / or category chip
    Landing->>Submit: GET /report/?category=<id>
    Submit->>Form: ReportForm(initial category)
    Form-->>Submit: Approved-category queryset
    Resident->>Submit: POST report, photo, location
    Submit->>Form: validate CSRF, fields, photo
    Submit->>Service: submit_report(**data)
    Service->>ORM: create Report with tracking code
    ORM->>DB: INSERT reports_report
    Service->>Route: route_report(report)
    Route->>ORM: category.agency status
    ORM->>DB: UPDATE report.agency
    Service->>ORM: create StatusHistory submitted
    ORM->>DB: INSERT reports_statushistory
    Service-->>Submit: report
    Submit-->>Resident: 302 /report/done/<code>/
```

Key source:

- `core/templates/home.html:125-134` category links
- `reports/views.py:10-31`
- `reports/forms.py:9-58`
- `reports/services.py:21-47`

Important: `submit_report` is not wrapped in `transaction.atomic`; a failure
after the Report insert can leave a report without history.

### 6.2 Public report tracking

```mermaid
sequenceDiagram
    actor Resident
    participant Track as reports.views.track
    participant Form as TrackingCodeForm
    participant Status as reports.views.status
    participant ORM as Django ORM
    participant Template as reports/status.html

    Resident->>Track: GET /track/
    Track-->>Resident: tracking form
    Resident->>Track: POST code
    Track->>Form: validate/uppercase
    Form-->>Track: code
    Track-->>Resident: 302 /track/<code>/
    Resident->>Status: GET /track/<code>/
    Status->>ORM: report by tracking_code
    Status->>ORM: history and report_schedule
    ORM-->>Status: report/history/schedule
    Status->>Template: workflow/current index
    Template-->>Resident: status, details, history
```

Key source:

- `reports/views.py:39-78`
- `reports/forms.py:63-70`
- `reports/templates/reports/status.html`

The public status template does not show reporter phone or changed-by staff
names.

### 6.3 Staff login and role redirect

```mermaid
sequenceDiagram
    actor Staff
    participant Login as LoginView
    participant Form as PlatformLoginForm
    participant Rule as login_block_reason
    participant Redirect as redirect_after_login
    participant Portal as portal.views.home
    participant Dashboard as dashboard.views.home

    Staff->>Login: GET /accounts/login/
    Login-->>Staff: login form
    Staff->>Login: POST username/password
    Login->>Form: authenticate
    Form->>Rule: confirm_login_allowed(user)
    Rule-->>Form: None or block message
    alt blocked
        Form-->>Login: ValidationError
        Login-->>Staff: 200 login form with error
    else allowed
        Login->>Redirect: LOGIN_REDIRECT_URL accounts:redirect
        alt superuser
            Redirect-->>Dashboard: /control/
        else approved agency profile
            Redirect-->>Portal: /agency/
        else no valid profile
            Redirect-->>Staff: /
        end
    end
```

Key source:

- `accounts/forms.py:7-13`
- `accounts/services.py:6-24`
- `accounts/views.py:7-27`
- `config/settings.py:106-107`

The agency staff decorator re-checks `login_block_reason` on every protected
request, so suspension locks an existing session out:
`accounts/decorators.py:23-44`.

### 6.4 Agency report status update

```mermaid
sequenceDiagram
    actor AgencyStaff
    participant Detail as portal.report_detail
    participant Post as portal.report_status
    participant Form as ScheduleStatusForm
    participant Collection as schedule_waste_report
    participant ReportService as reports.change_status
    participant ORM as Django ORM
    participant DB as SQLite

    AgencyStaff->>Detail: GET /agency/reports/<pk>/
    Detail->>ORM: report filtered by own agency
    Detail-->>AgencyStaff: valid next status form
    AgencyStaff->>Post: POST status/note/schedule
    Post->>Form: validate status and schedule
    alt scheduled waste
        Post->>Collection: schedule_waste_report
        Collection->>ReportService: change_status(... schedule)
        ReportService->>ORM: update Report.status
        ReportService->>ORM: create StatusHistory
        Collection->>ORM: update_or_create ReportSchedule
        ORM->>DB: transaction writes
    else other transition
        Post->>ReportService: change_status
        ReportService->>ORM: update Report/status history
    end
    Post-->>AgencyStaff: 302 detail with message
```

Key source:

- `portal/views.py:259-309`
- `portal/forms.py:7-34`
- `collection/services.py:11-30`
- `reports/services.py:50-92`

### 6.5 Super-admin agency approval/suspension

```mermaid
sequenceDiagram
    actor Superuser
    participant Detail as agencies.agency_detail
    participant Post as agency_approve/suspend
    participant Service as agencies.services
    participant ORM as Django ORM
    participant DB as SQLite

    Superuser->>Detail: GET /control/agencies/<pk>/
    Detail-->>Superuser: status actions
    Superuser->>Post: POST approve/suspend
    Post->>Service: approve_agency or suspend_agency
    Service->>Service: verify user.is_superuser
    Service->>ORM: set status and approval metadata
    ORM->>DB: UPDATE agencies_agency
    Service-->>Post: success
    Post-->>Superuser: 302 detail + message
```

Key source:

- `agencies/views.py:100-130`
- `agencies/services.py:5-31`
- `agencies/templates/agencies/detail.html`

No agency status change is set directly in the views; all state changes go
through `agencies/services.py`.

---

## 7. Security, Auth & Access Control

### 7.1 Authentication

- Django `AuthenticationForm`/`LoginView`
- Username/password, not email
- Django `create_user` and `set_password`
- Session-based authentication
- `LoginView` uses `PlatformLoginForm`

Evidence:

- `accounts/urls.py:9-20`
- `accounts/forms.py:7-13`
- `accounts/services.py:27-45`

The exact password hasher is **Unverified / Unknown** from repository source;
no `PASSWORD_HASHERS` override exists, so Django's default applies.

### 7.2 Authorization

| Permission | Implementation |
|---|---|
| Superuser pages | `superadmin_required` checks authenticated and `is_superuser` |
| Agency staff pages | `agency_staff_required` checks login, profile, agency, and login block reason |
| Agency report isolation | `Report.objects.filter(agency=agency)` / `get_object_or_404(... agency=agency)` |
| Report status permission | `change_status` allows superuser or own-agency staff |
| Agency status changes | `agencies.services` checks `is_superuser` |
| Agency assignment | `assign_agency` checks superuser and approved agency |

Evidence:

- `accounts/decorators.py:12-44`
- `portal/views.py:259-309`
- `reports/services.py:50-104`
- `agencies/services.py:5-31`

### 7.3 Session and CSRF

- Django database-backed session table exists
- `request.session` stores report cooldown timestamp
- CSRF middleware is enabled
- Templates include `{% csrf_token %}` in POST forms
- Logout is POST

Evidence:

- `config/settings.py:46-56`
- `reports/views.py:21-31`
- `templates/base.html:107-113`
- `reports/templates/reports/submit.html:10-21`

### 7.4 Input validation

- `ReportForm` restricts category queryset to approved-agency categories
- `ReportForm.clean_photo` rejects photos >5MB
- Django `ImageField` validation rejects non-images
- `TrackingCodeForm` strips and uppercases code
- `StatusForm` validates allowed next statuses and schedule requirement
- `ScheduleForm` uses model fields and approved-agency queryset for superusers
- `AgencyForm` uses model validation

Evidence:

- `reports/forms.py:9-70`
- `reports/forms.py:73-102`
- `collection/forms.py:8-29`
- `agencies/forms.py:6-10`

### 7.5 Abuse protections

- Public report honeypot field `website`
- 30-second per-session report cooldown
- Photo size/type validation
- Tracking codes are random uppercase alphanumeric, 8 chars after `UMG-`

Evidence:

- `reports/views.py:10-31`
- `reports/forms.py:9-58`
- `reports/services.py:21-27`

No IP-based rate limiting or CAPTCHA exists.

### 7.6 CORS and API

- No CORS configuration or CORS package
- No REST API or DRF
- Browser requests are same-origin server-rendered requests

**CORS is not a current requirement**, but it would be required for a future
separate frontend/API.

### 7.7 Security weaknesses

| Issue | Evidence | Impact | Recommended fix |
|---|---|---|---|
| Development secret default | `config/settings.py:10-13` | Unsafe production if env not set | Require env secret in production |
| `DEBUG=True` default | `config/settings.py:15` | Debug details in production | Default False; explicit dev override |
| No secure cookie/HSTS/SSL settings | `config/settings.py` | Session/CSRF exposure and downgrade risk | Add env-controlled production settings |
| Console mail backend | `config/settings.py:111-115` | No real email | Configure SMTP in production |
| No CSP or security headers beyond Django defaults | `config/settings.py:46-56` | XSS/resource-loading risk | Add CSP and security headers |
| Public tracking code is enumerable-ish | 8 random chars; no rate limit | Abuse possible | Add rate limiting or cooldown |
| Reporter phone is stored without public display | `reports/models.py:38`, `reports/templates/reports/status.html` | Private field is protected by template, not API | Keep public template strict; future API needs explicit serializers |

---

## 8. Mock vs. Real Implementations & Technical Debt

### 8.1 Real implementations

- Agency approval/rejection/suspension is real service-backed behavior.
- Report submission, routing, status history, transitions, assignment, and
  waste schedule linking are real.
- Public tracking and status timeline are real.
- Agency and super-admin report isolation is real.
- Agency portal dashboard metrics and charts use real report data.
- Public schedule filters and active/inactive data are real.
- Landing preview uses latest real report when one exists.

### 8.2 Mock, placeholder, or unavailable UI

| Item | Evidence | Status |
|---|---|---|
| Notifications | `templates/base.html:211-225` | Honest empty state; no notification backend |
| Schedule request | `collection/templates/collection/public_schedules.html:92-105` | Explicitly unavailable |
| Sector | `collection/templates/collection/public_schedules.html:72-76` | Model has no sector field |
| Crew | `collection/templates/collection/public_schedules.html:77-80` | Model has no crew field |
| Assignee | `portal/templates/portal/home.html:140-147`, `portal/templates/portal/report_list.html:42-48` | Always “Unassigned”; Report has no assignee |
| Landing example preview | `core/templates/home.html:45-72` | Used only when no real report exists |
| Stylized Kigali map | `core/templates/home.html:28-43` | Illustrative SVG, not real coordinates |
| Staff search | `templates/base.html:89-103` | Uses tracking endpoint, not global search |

### 8.3 Technical debt inventory

| Issue | Evidence | Impact | Recommended fix |
|---|---|---|---|
| Analytics helpers live in view | `portal/views.py:21-133` | Hard to test/reuse; view bloated | Extract `portal/services.py` or reports analytics service |
| Backlog trend is O(N×7) | `portal/views.py:95-133` | Slow for large report sets | Aggregate status history by date or cache |
| Delta semantics are created-at based | `portal/views.py:21-29`, `portal/views.py:157-179` | “Open/resolved vs previous period” is not transition-aware | Define and compute status transition metrics |
| Hardcoded portal unassigned count | `portal/views.py:208` | Metric is not computed | Remove or compute from report query |
| `change_status` and schedule validation duplicated | `reports/services.py:68-79`, `collection/services.py:11-29` | Drift risk | Centralize schedule validation |
| `submit_report` not atomic | `reports/services.py:36-47` | Partial Report without history | Wrap in `transaction.atomic` |
| `change_status` not atomic | `reports/services.py:50-92` | Partial status/history | Wrap status + history in transaction |
| Agency admin reject action has no reason | `agencies/admin.py:31-35` | Admin rejection can omit reason | Add reason form/action |
| Dialog close listeners attached repeatedly | `static/js/main.js:19-40` | Duplicate focus restore listeners | Attach one listener per dialog |
| Duplicate stale templates | `core/templates/core/home.html`, `dashboard/templates/home.html` | Dead code/confusion | Remove unused templates |
| Seed script prints demo password | `seed_demo.py:97-99` | Credentials appear in terminal/log | Print username only or use env |
| External font/Leaflet CDN | `templates/base.html:8-10`, portal/dashboard templates | Offline/CORS/failure risk | Vendor assets or document fallback |
| `Next pickup window` is only a time window | `collection/models.py:20-24`, schedule template | No next date/next occurrence | Add date/recurrence model only after approval |
| Status choices are not DB constraints | `reports/models.py:6-13`, `agencies/models.py:6-11` | Invalid DB values possible outside ORM | Add DB check constraints only with migration approval |
| No crew/sector fields | `collection/models.py`, `reports/models.py` | UI cannot show real crew/sector | Requires model/migration approval |
| No schedule request backend | `collection/templates/collection/public_schedules.html:101-105` | Request button intentionally absent | Add model/view/form in a later phase |
| No notification backend | `templates/base.html:211-225` | Notification UI is empty | Add model/service/API only when required |
| No CSV export | No matching endpoint/service found | Export unavailable | Add explicit endpoint if required |
| No global search backend | Staff search posts to tracking endpoint | Search is code-only | Add report search view/service |
| `public_schedules` exposes inactive/all | `collection/views.py:91-119` | Public page can show inactive records | Confirm intended UX; hide inactive by default |
| `reports/views.status` assumes valid status in workflow | `reports/views.py:70-78` | Unknown status crashes | Guard status/workflow |

### 8.4 Circular dependency check

No circular Python import was found in the audited source.

The one-way dependency direction is preserved:

- `collection.services` imports `reports.services`
- `reports.services` imports `accounts.services`
- `accounts.models` uses string FK to `agencies.Agency`
- `agencies` does not import `accounts`

---

## 9. Local Development & Execution

### 9.1 Setup

From the project folder containing `manage.py`:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 8001
```

Source: `README.md:10-25`, `requirements.txt:1-2`.

### 9.2 Environment variables

The source reads:

- `SECRET_KEY`
- `DEBUG`
- `ALLOWED_HOSTS`

Evidence: `config/settings.py:10-24`.

PowerShell example:

```powershell
$env:SECRET_KEY = "replace-with-a-long-random-value"
$env:DEBUG = "False"
$env:ALLOWED_HOSTS = "localhost,127.0.0.1"
```

The repository does not provide a `.env` loader. `.env` is ignored.

### 9.3 Migrations

```powershell
python manage.py makemigrations
python manage.py migrate
python manage.py showmigrations
python manage.py makemigrations --check --dry-run
```

Current audit result:

- `showmigrations`: all installed migrations applied
- `makemigrations --check --dry-run`: `No changes detected`

### 9.4 Tests and checks

```powershell
python manage.py check
python manage.py test
python manage.py check --deploy
```

Current test source inventory:

- accounts: 11 test methods
- agencies: 7
- collection: 8
- core: 3
- dashboard: 7
- portal: 13
- reports: 25

Total: 74 test methods.

### 9.5 Demo seed

The repository contains an ignored `seed_demo.py`. The README's command is:

```powershell
python manage.py shell -c "exec(open('seed_demo.py', encoding='utf-8').read())"
```

The script:

- Requires an active superuser
- Creates/updates WASAC
- Approves WASAC via service
- Creates categories
- Creates/updates `wasac_ops`
- Links `agency_staff1` to WASAC

Evidence: `seed_demo.py:1-99`.

---

## 10. Prioritized Roadmap & Unverified Areas

### 10.1 Short-term critical fixes

1. Make `submit_report` and `change_status` atomic.
2. Extract portal analytics helpers from views and define delta semantics.
3. Remove hardcoded `unassigned_count=0` or compute it.
4. Add a reason form to agency admin rejection.
5. Remove stale `core/templates/core/home.html` and
   `dashboard/templates/home.html`.
6. Stop seed scripts from printing passwords.
7. Configure production security settings through environment variables.
8. Add explicit status guard to `reports.views.status`.

### 10.2 Medium-term improvements

1. Add a notification model/service and real notification UI.
2. Add report search endpoint; keep tracking-code lookup as a fast path.
3. Add crew/sector fields only after explicit model/migration approval.
4. Add schedule request model/view/form.
5. Add CSV export endpoint.
6. Vendor font/Leaflet assets or document CDN fallback.
7. Add API-level tests for future integration, but do not introduce DRF unless
   separately requested.
8. Add browser-level regression tests for the audited viewport matrix.

### 10.3 Long-term improvements

1. Add optional asynchronous task queue for notifications and analytics.
2. Add a dedicated analytics service and query cache.
3. Add explicit database check constraints for statuses.
4. Consider PostgreSQL for production concurrency and GIS needs.
5. Add real Kinyarwanda localization only after content requirements are known.

### 10.4 Questions & Unverified Areas

- **Unverified / Unknown:** Production hosting, reverse proxy, TLS, DNS, and
  allowed host values.
- **Unverified / Unknown:** Exact production secret and deployment secrets.
- **Unverified / Unknown:** Exact Django password hasher selected at runtime.
- **Unverified / Unknown:** Whether the current `db.sqlite3` is a production
  database or only local demo data.
- **Unverified / Unknown:** Real crew assignment requirements.
- **Unverified / Unknown:** Real sector field requirements.
- **Unverified / Unknown:** Whether schedule requests should be an agency
  request or public request.
- **Unverified / Unknown:** Notification delivery channel (in-app, email,
  SMS).
- **Unverified / Unknown:** Whether CSV export should include private reporter
  fields.
- **Unverified / Unknown:** Whether the public tracking code should be
  rate-limited by IP.
- **Unverified / Unknown:** Whether the external Leaflet/Google Fonts CDNs are
  acceptable in production.
- **Unverified / Unknown:** Whether the current responsive layout was tested
  on real hardware; browser viewport audit was performed, not physical device
  testing.

---

## Final assessment

The repository is a coherent Django server-rendered application with clear
domain boundaries and a mostly sound one-way dependency direction. The most
important strengths are:

- Centralized agency status and report workflow services
- Role-aware login and per-request agency suspension checks
- Real report routing, tracking, status history, and scheduling
- Migration/schema consistency
- No DRF or unnecessary frontend framework
- Honest empty states for unavailable crew, sector, notifications, and schedule
  requests

The highest-risk issues are:

- Non-atomic report creation/status transitions
- Analytics logic embedded in views with ambiguous delta semantics
- Development security defaults
- No real notification/search/export/crew/sector/schedule-request backend
- Seed script password logging

These are incremental fixes, not reasons for a rewrite.
