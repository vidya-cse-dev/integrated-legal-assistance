
# Integrated Legal Assistance and Case Analytics

A team project to provide legal assistance, lawyer-related services, and court case analytics through a shared application.

## Project Modules

- **Public User:** Legal information and assistance.
- **Lawyer:** Lawyer services and case-related functionality.
- **Court/Admin:** Court access approval, authorized data uploads, data quality checks, and case analytics.

## Technology Stack

- Frontend: React.js + Vite
- Backend: Python + FastAPI
- Database: MySQL
- Data Analysis and Machine Learning: pandas and scikit-learn
- Version Control: Git and GitHub

## Shared Project Structure

```text
integrated-legal-assistance/
├── frontend/
├── backend/
├── database/
├── datasets/
├── docs/
├── .gitignore
└── README.md
```

## Development Guidelines

1. Coordinate shared-file changes with the team.
2. Use feature branches for module development.
3. Agree on API contracts and database changes before integration.
4. Never commit passwords, API keys, or confidential court data.
5. Test changes before opening a pull request.

## Setup Status

Initial shared folders created. Frontend, backend, and database implementation will be added after the team agrees on the shared conventions.

## Administrator authentication setup

The authentication, helpdesk, document and audit schemas are additive. Back up
the database, then apply `database/migrations/001_admin_auth.sql` followed by
`database/migrations/002_helpdesk_documents_audit.sql` once using the
database's normal deployment process. Do not run either script against tables
that already exist without first checking the schema.

Court staff registration also uses the additive
`database/migrations/003_court_staff_designation.sql` migration. Before applying
it, inspect `information_schema.columns`:

```sql
SELECT column_name
FROM information_schema.columns
WHERE table_schema = DATABASE()
  AND table_name = 'court_access_requests'
  AND column_name = 'designation';
```

Apply the migration only if that query returns no rows. The migration is not run
by the application or tests and does not modify existing rows. Existing
requests remain valid with a null designation.

Public-user authentication, legal-query history, lawyer directory records, and
consultation requests use the additive
`database/migrations/004_user_features.sql` migration. Back up the database and
confirm that none of its target tables already exist before applying it. The
six seeded lawyer records are demo profiles matching the frontend sample
directory; replace them with verified lawyer records before using the directory
in production.

Set `AUTH_TOKEN_SECRET` in the backend environment to a cryptographically
random value of at least 32 bytes. This secret signs both staff and public-user
tokens. Create the first administrator from the backend directory with
`APP_ENV=development` and a development database:

```powershell
python -m app.scripts.create_admin
```

The command refuses to run outside development and prompts for the administrator
email and password; no default credentials are created. New court staff register
with their full name, email, court details, designation, and password
confirmation. Registration creates a password-hashed staff account linked to a
pending access request. The staff member can sign in after an administrator
approves that request. Older approved requests without a staff account can
still use an administrator-issued, time-limited invitation.
Court documents are stored under `private_storage/`, outside the frontend's
public assets; keep that directory on protected persistent storage and include
it in the application's private-data backup policy.

### Development court staff provisioning

For a repeatable local test account, first create or approve a specific court
access request using the Admin Dashboard. In a development backend environment,
provision an account for that approved request by ID:

```powershell
Set-Location C:\Projects\integrated-legal-assistance\backend
python -m app.scripts.provision_dev_staff --access-request-id 123
```

The command requires `APP_ENV=development`, prompts for the password, refuses
pending or rejected requests, and does not change approvals or reset existing
credentials. Point the development environment at a development database;
never use this shortcut in production.

### Local startup

Configure database settings and `AUTH_TOKEN_SECRET` in the project-root `.env`.
Create `frontend/.env.local` from `frontend/.env.example`, and adjust
`VITE_API_BASE_URL` if the backend is not at `http://127.0.0.1:8000`.

```powershell
# Terminal 1
Set-Location C:\Projects\integrated-legal-assistance\backend
python -m uvicorn app.main:app --reload

# Terminal 2
Set-Location C:\Projects\integrated-legal-assistance\frontend
npm run dev
```

Email-and-password login does not require Google OAuth. Existing
`google_subject` columns and any `google_login_nonces` table are left untouched;
the current inspected development database has no `google_login_nonces` table,
and the password login flow does not query it.

### Court dataset analytics

Authenticated court staff can open **Dataset Analytics** from the court
workspace sidebar. The page lists the staff member's own uploads and shows
validation and approval status for each file. Analytics are available only
after a dataset is valid and an administrator approves it. Pending, rejected,
or invalid uploads show their recorded status and validation counts without
exposing analytics.

The analytics API is
`GET /admin/datasets/analytics/mine?dataset_id=<id>`. Optional filters are
`case_type`, `status`, `court_name`, `date_from`, and `date_to`. Its
`dataset_wide` aggregates and `column_profile` are calculated from the selected
stored dataset; `court_specific` metrics separately count records matching the
authenticated staff member's approved court. Missing analytics columns produce
unavailable/empty metrics while the dataset column profile remains available.
The uploaded dataset is not imported into or combined with live operational
case records.
