# Umuganda-Net JSON API

Base URL: `/api/v1/`

Implemented with Django 6.1.4, DRF 3.18.x at commit
`11875a38f483cea69d8ef2fd9ede6b96fb602ec4`, and django-cors-headers 4.9.0.

This document describes the API as implemented in the repository.

## Authentication

The API uses Django REST Framework `TokenAuthentication` only.

```http
Authorization: Token <key>
```

Session authentication and CSRF authentication are not enabled. Public endpoints
set `authentication_classes = []`, so an invalid or stale token does not cause a
401 on a public endpoint.

The token is a database-backed DRF authtoken. `POST /auth/login/` reuses an
existing token for the user.

## CORS

`CorsMiddleware` is first in middleware. Allowed origins come from
`CORS_ALLOWED_ORIGINS`, comma-separated. Defaults:

```text
http://127.0.0.1:5500,http://localhost:5500
```

No wildcard origin is configured.

## Pagination

Paginated endpoints use `PageNumberPagination`, page size 20:

```json
{
  "count": 42,
  "next": "http://.../api/v1/.../?page=2",
  "previous": null,
  "results": []
}
```

## Uniform errors

Every failure uses:

```json
{
  "detail": "Human-readable message",
  "code": "machine_code",
  "errors": {}
}
```

`errors` contains field messages when applicable.

| Code | HTTP | Meaning |
|---|---:|---|
| `validation_error` | 400 | Django/DRF validation failure |
| `invalid_credentials` | 400 | Username/password failure |
| `not_authenticated` | 401 | Missing/invalid token |
| `account_blocked` | 403 | Exact `login_block_reason` message |
| `permission_denied` | 403 | Wrong role or permission |
| `not_found` | 404 | Object or code not found |
| `invalid_transition` | 400 | Report status transition invalid |
| `throttled` | 429 | Rate limit; includes `retry_after` |

## Throttling

The default cache is used.

| Scope | Rate |
|---|---|
| `login` | 10/min |
| `public_report` | 10/hour |
| `public_report_burst` | 2/min |
| `public_lookup` | 120/hour |

Tests clear the cache in `setUp`.

## Shared shapes

### USER

```json
{
  "id": 1,
  "username": "staff",
  "first_name": "Jean",
  "last_name": "Mugisha",
  "role": "agency_staff",
  "agency": {
    "id": 1,
    "short_name": "WASAC",
    "name": "Water and Sanitation Corporation",
    "status": "approved"
  }
}
```

Superadmins use role `"superadmin"` and `agency: null`.

### REPORT_ITEM

```json
{
  "id": 10,
  "tracking_code": "UMG-ABCDEFGH",
  "category": {"id": 1, "name": "Water leak", "kind": "infrastructure"},
  "status": "submitted",
  "status_label": "Submitted",
  "agency": {"id": 1, "short_name": "WASAC"},
  "district": "Gasabo",
  "location_text": "Near the school",
  "has_location": true,
  "description_excerpt": "First 140 characters of description",
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

`description_excerpt` is stripped of HTML and limited to 140 characters.

### SCHEDULE

```json
{
  "id": 3,
  "agency": {"id": 1, "short_name": "WASAC"},
  "district": "Gasabo",
  "weekday": "tue",
  "weekday_label": "Tuesday",
  "time_window": "06:00-10:00",
  "notes": "",
  "active": true
}
```

## Auth endpoints

### POST `/auth/login/`

Public. `throttle_scope=login`.

Request:

```json
{"username": "staff", "password": "test-password"}
```

Response 200:

```json
{"token": "<redacted>", "user": {"id": 2, "username": "staff", "role": "agency_staff"}}
```

Failures:

- 400 `invalid_credentials`
- 403 `account_blocked` with exact login-block reason

### POST `/auth/logout/`

Token required. Deletes the token. Response 204.

### GET `/me/`

Token required. Response `USER`.

## Public endpoints

### GET `/public/stats/`

No auth.

```json
{
  "reports_total": 42,
  "reports_resolved": 11,
  "agencies": 4,
  "categories": 8,
  "latest_report": {
    "category": "Water leak",
    "kind": "infrastructure",
    "status": "submitted",
    "district": "Gasabo",
    "created_at": "2026-12-24T10:00:00Z"
  }
}
```

### GET `/public/categories/`

No auth. Unpaginated. Only categories whose agency is approved.

### GET `/public/agencies/`

No auth. Unpaginated. Approved agencies only.

### POST `/public/reports/`

No auth. `throttle_scope=public_report` and
`public_report_burst`. Multipart/form-data.

Fields:

- `category` required primary key
- `description` required
- `latitude` and `longitude` required
- `photo` optional
- `location_text`, `district`, `reporter_name`, `reporter_phone`
- `website` honeypot

Coordinates must both be present and inside Rwanda. Photos are JPEG/PNG/WebP,
maximum 5 MB, re-encoded to JPEG 1600px and EXIF stripped.

Response 201:

```json
{"tracking_code": "UMG-ABCDEFGH"}
```

Honeypot returns fake 201 with `UMG-HONEYPOT` and creates nothing.

### GET `/public/reports/<code>/`

No auth. `throttle_scope=public_lookup`. Code lookup is case-insensitive.

Response contains tracking code, category, description, status, workflow,
current step, agency, district/location, coordinates, absolute photo URL,
timestamps, history, and schedule. It does not expose reporter name/phone or
changed-by staff identity.

### GET `/public/schedules/?district=&weekday=`

No auth. Active schedules only.

```json
[
  {
    "id": 3,
    "agency": {"id": 1, "short_name": "WASAC"},
    "district": "Gasabo",
    "weekday": "tue",
    "weekday_label": "Tuesday",
    "time_window": "06:00-10:00",
    "notes": ""
  }
]
```

## Agency staff endpoints

Permission: `IsAgencyStaff`. The request is always scoped to
`request.user.profile.agency`. A suspended agency is blocked on the next request.

### GET `/agency/summary/?range=7d|30d|90d`

Default 30d.

```json
{
  "range": "30d",
  "totals": {"total": 10, "open": 6, "in_progress": 4, "resolved": 4},
  "by_status": {"submitted": 2, "verified": 2, "dispatched": 2, "scheduled": 0, "resolved": 3, "collected": 1},
  "by_category": [{"category": "Water leak", "count": 5}],
  "trend": [{"date": "2026-12-01", "created": 1, "closed": 0}],
  "avg_response_hours": 12.5,
  "recent_reports": []
}
```

`avg_response_hours` is null if no closed report has a resolved timestamp.

### GET `/agency/reports/?status=&category=&search=&ordering=&page=`

Paginated `REPORT_ITEM`. `search` is case-insensitive across tracking code,
location text, district, description, and category name. Allowed ordering:

- `created_at`
- `-created_at` default
- `updated_at`
- `-updated_at`

### GET `/agency/reports/<id>/`

`REPORT_DETAIL`.

### POST `/agency/reports/<id>/status/`

Request:

```json
{"status": "verified", "note": "Checked"}
```

For scheduled waste reports:

```json
{"status": "scheduled", "schedule_id": 3}
```

Response `REPORT_DETAIL`.

### GET `/agency/reports/map/?bbox=minLng,minLat,maxLng,maxLat`

GeoJSON. Only open reports with coordinates for the user's agency.

### GET/POST `/agency/schedules/?district=`

GET returns paginated `SCHEDULE`, including inactive schedules.

POST creates a schedule for the user's agency. Body does not accept agency.

### GET/PATCH `/agency/schedules/<id>/`

Own-agency schedule only. No DELETE.

## Super-admin endpoints

Permission: `IsSuperAdmin`.

### GET `/admin/summary/?range=7d|30d|90d`

Default 30d. Returns totals, status counts, agency/district summaries, trend,
and recent reports.

### GET `/admin/reports/?status=&agency=&category=&district=&unassigned=true&search=&ordering=&page=`

Paginated `REPORT_ITEM`.

### GET `/admin/reports/<id>/`

`REPORT_DETAIL`.

### POST `/admin/reports/<id>/status/`

Same status request/response as agency staff.

### POST `/admin/reports/<id>/assign/`

```json
{"agency_id": 1}
```

Only approved agencies are accepted.

### POST `/admin/agencies/<id>/route-waiting/`

```json
{"assigned": 5}
```

### GET `/admin/reports/map/?bbox=&agency=&category=&status=&district=&unassigned=true`

GeoJSON with super-admin filters.

### GET/POST `/admin/agencies/?status=`

GET unpaginated `AGENCY` list. POST creates pending agency.

### GET/PATCH `/admin/agencies/<id>/`

PATCH accepts name, short_name, email, phone only. Status is not writable.

### POST `/admin/agencies/<id>/approve/`

Approves or reinstates.

### POST `/admin/agencies/<id>/reject/`

```json
{"reason": "Reason"}
```

Reason must be non-empty.

### POST `/admin/agencies/<id>/suspend/`

Suspends.

### GET/POST `/admin/schedules/`

GET paginated schedules across all agencies. POST requires approved `agency_id`.

### GET/PATCH `/admin/schedules/<id>/`

Patch schedule fields. No DELETE.

## GeoJSON

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": {
        "type": "Point",
        "coordinates": [30.05, -1.95]
      },
      "properties": {
        "id": 10,
        "tracking_code": "UMG-ABCDEFGH",
        "category": "Water leak",
        "kind": "infrastructure",
        "status": "submitted",
        "status_label": "Submitted",
        "agency": "WASAC",
        "created_at": "2026-12-24T10:00:00Z"
      }
    }
  ],
  "without_location": 5,
  "truncated": false
}
```

Only open reports with both coordinates are included. The cap is 2000.

## Differences from the original specification

- The API was implemented with DRF 3.18.x, using the installed Django 6.1-compatible
  commit; Django was not downgraded.
- `portal`'s `unassigned_count` is computed for waiting reports belonging to the
  agency's categories, not hardcoded.
- `description_excerpt` is implemented as plain text, HTML stripped, 140 chars.
- `REPORT_DETAIL.schedule` uses the public schedule shape; full schedule fields
  are returned only in `available_schedules`.
- The public schedule list includes `id` and `notes`, matching the implemented
  C2 shape.
- `REPORT_DETAIL.schedule` uses the public schedule shape; full schedule data is
  only used in `available_schedules`.
- Category CRUD, staff-user management, notifications, global search, CSV
  export, crew, sector, schedule requests, PostGIS, and template/UI redesign
  remain out of scope.
- No model change or migration was made in the project apps.
