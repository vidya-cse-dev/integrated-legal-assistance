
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

## Database setup and migrations

For a new local database, create `legal_assistance_dev` in MySQL Workbench, then
inspect `information_schema.tables` and apply the migrations below one at a
time. Back up any non-empty database first. Do not execute the fresh-install
base migration `000` if either `court_access_requests` or `court_cases` already
exists; stop and reconcile the actual schema rather than trying to continue
through partial migrations.

1. `database/migrations/000_court_core.sql` creates the missing base
  `court_access_requests` and `court_cases` tables.
2. `database/migrations/001_admin_auth.sql` creates shared staff accounts and
  invites; it depends on `court_access_requests`.
3. `database/migrations/002_helpdesk_documents_audit.sql` creates helpdesk,
  document, and audit tables; it depends on `auth_users` and `court_cases`.
4. `database/migrations/003_court_staff_designation.sql` adds `designation`.
  Before applying it, inspect `information_schema.columns`:

```sql
SELECT column_name
FROM information_schema.columns
WHERE table_schema = DATABASE()
  AND table_name = 'court_access_requests'
  AND column_name = 'designation';
```

  Apply migration 003 only if this query returns no rows. Existing requests
  remain valid with a null designation.

5. `database/migrations/004_user_features.sql` creates the legacy User module
  tables that migration 005 reads for public-account and query migration. Its
  six seeded lawyer rows are demo data and are not promoted to active profiles.
6. `database/migrations/005_shared_legal_workflow.sql` creates the shared
  AuthUser-backed User/Lawyer workflow and copies eligible legacy public
  accounts and queries. It intentionally leaves legacy consultation requests
  untouched because they lack reliable lawyer-account identities.
7. `database/migrations/006_auth_google_subject.sql` adds the nullable
  `google_subject` column expected by the current `AuthUser` ORM model. Check
  `information_schema.columns` first and apply only if the column is absent.

Migrations are manual; the application and tests do not run them. Do not rerun
an already-applied migration. Check each target table and conditional column
before proceeding, and stop if the live schema differs from these assumptions.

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

Email-and-password login does not require Google OAuth. Migration 006 only adds
the nullable `google_subject` field used by the shared account model; the
password login flow does not query a `google_login_nonces` table.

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

## NLP legal-query classification

The user layer includes an authenticated `POST /api/v1/legal-query/classify`
endpoint. It classifies the question locally with a scikit-learn pipeline made
of word/bigram TF-IDF features and Logistic Regression probabilities; it does
not call Ollama. The frontend waits until the question has been idle for 650 ms,
displays the predicted category and model probability, and lets users change
the category before requesting the existing Ollama legal response.

The starter data is `datasets/legal_query_classification.csv`. All rows are
synthetic development examples written for this project, not real-world data
or legal advice. The small dataset is for demonstrating the pipeline only;
metrics from its held-out split are not estimates of production accuracy.
Improve and review the labeled data before relying on the model with real
users.

Use Python 3.10 or newer. Install backend dependencies from the backend directory:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Train and evaluate using a reproducible stratified 75/25 split and fixed random
seed. This writes the pipeline artifact used by the API and a JSON metrics
report:

```powershell
python scripts\train_legal_query_classifier.py
```

The script reports accuracy, macro precision, macro recall, macro F1, per-class
metrics, and the confusion matrix. Every supported category needs at least four
labeled examples. Training fails clearly for missing, insufficient, or
unsupported categories. Retrain after changing the dataset. Start the API from
the backend directory after configuring the existing database and
`AUTH_TOKEN_SECRET`:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Install and start the frontend:

```powershell
cd ..\frontend
npm install
npm run dev
```

Example authenticated request:

```http
POST /api/v1/legal-query/classify
Authorization: Bearer <access-token>
Content-Type: application/json
```

```json
{"question":"My landlord refuses to return my rental deposit."}
```

Example response from the checked-in starter model:

```json
{
  "predicted_category": "Property Law",
  "confidence": 0.4129428591535477,
  "is_uncertain": false,
  "model_type": "TF-IDF + Logistic Regression"
}
```

`confidence` is the Logistic Regression model's `predict_proba` value, not a
calibrated real-world certainty. `is_uncertain` flags low top-class probability
or a small difference between the two most likely class probabilities. The
existing authenticated `/api/v1/legal-chat` route still calls Ollama and saves
one `legal_queries` row after a successful answer, using the authenticated
user ID and the final category chosen in the UI. Classification does not write
query records; the existing schema is reused.

For the starter dataset (140 synthetic examples, 105 training and 35 held-out
test examples, stratified by category, random seed 42), measured held-out
accuracy is **0.686**, macro precision **0.676**, macro recall **0.686**, and
macro F1 **0.665**. Per-class results and the confusion matrix are in
`backend/reports/legal_query_classifier_metrics.json`. These results only
measure a small synthetic dataset; they do not estimate real-world
performance. Logistic Regression `predict_proba` values are model probabilities,
not calibrated estimates of real-world correctness. The UI labels them as model
probabilities and flags low values or close class scores for review.
The current review flag is raised below a 0.40 top-class probability or a
0.08 margin between the two top categories; users can still change the category.

### Shared User/Lawyer accounts and legal workflow

The User and Lawyer modules use the existing `auth_users` account and signed
token system. Public profiles are stored separately in `user_profiles` and
`lawyer_profiles`; the old `users`, `lawyers`, `legal_queries`, and
`consultation_requests` tables created by migration 004 are retained as legacy
source data and are no longer the active API identity store.

Back up the database and inspect the migration history before applying
`database/migrations/005_shared_legal_workflow.sql`. It is additive and creates
profile, query, request, availability, appointment, message, and notification
tables. It also migrates public accounts and queries by email. Legacy
consultation requests remain in `consultation_requests`: migration 004 did not
record a lawyer account identity, so those requests cannot be safely assigned
to a new `lawyer_profiles` row automatically. Conflicting public-account emails
are also left untouched for explicit reconciliation. The migration is not run
automatically. Confirm that the new target tables do not already exist before
applying it; never rerun it as a repair script.

Lawyers configure future slot start/end times and mode from the Lawyer
Dashboard. Submitted times must include an offset and are stored as UTC. Users
can book only configured, unbooked slots for an approved consultation request.
Appointments remain `pending_confirmation` until the lawyer confirms, rejects,
or proposes another configured slot. Request and appointment statuses are
separate. Private consultation messages require an approved request and are
restricted to its two participants. Notifications are stored for their
recipient in `user_notifications`.

Relevant API routes include `POST /api/v1/legal-queries`,
`POST /api/v1/legal-chat`, `GET /api/v1/legal-queries/my`,
`GET /api/v1/lawyers/recommendations`, `POST /api/v1/consultations`,
`GET /api/v1/consultations/my`, `GET /api/v1/lawyer/requests`,
`PATCH /api/v1/lawyer/requests/{id}/decision`,
`POST/GET /api/v1/lawyer/availability`, `GET /api/v1/lawyers/{id}/availability`,
`POST /api/v1/appointments`, and role-scoped appointment/chat routes under
`/api/v1/lawyer`, `/api/v1/appointments`, and `/api/v1/consultations`.

Lawyer recommendations use active linked profiles matched by specialization;
city, preferred language, configured availability, and experience refine the
ordering when recorded. No demo profile is inserted into the active directory.
The local Ollama service is optional: when it is unavailable, the query remains
saved and the API returns a clearly labeled general-information baseline in
English, Hindi, or Kannada without generating legal citations. This baseline
does not replace advice from a qualified lawyer.

Run backend tests from `backend` with `python -m unittest discover -s tests`,
and frontend tests from `frontend` with `npm test`. Frontend lint/build checks
are `npm run lint` and `npm run build`.
