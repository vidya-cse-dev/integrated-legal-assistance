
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

## Lawyer case ML

The Lawyer ML training pipeline reads the available
`datasets/court/court_admin_historical_case_dataset.csv` and writes normalized
case data and evaluation reports to `datasets/processed/lawyer_ml/`. Trained
pipelines are written to `backend/app/lawyer/ml/saved_models/`.

Run from the repository root in PowerShell:

```powershell
Set-Location C:\Projects\integrated-legal-assistance\backend
python -m pip install -r requirements.txt
python -m app.lawyer.ml.train_models --as-of-date 2026-11-10
python -m pytest tests/test_lawyer_ml.py -q
```

## ML evaluation

From the project root, evaluate the implemented Public User, Lawyer, and
Court/Admin models and analytics with:

```powershell
python evaluation/evaluate_all_models.py
```

The evaluator writes timestamped CSV, JSON, TXT, confusion-matrix, comparison,
feature-importance reports, and per-run training-partition candidate models
under `evaluation/results/`. Candidate artifacts are explicitly marked
experimental and are never copied over deployed models. The fixed-seed
cross-validation folds use only each model's training partition; the Court
filing-time duration candidate uses filing-time fields and chronological
holdout/CV. The activity-rich Court duration analysis is retained as a
retrospective diagnostic and is not a filing-time prediction.

The evaluator uses local datasets and saved artifacts only; it does not call
external model APIs or modify source datasets. Synthetic/sample and
unverified-provenance metrics are exploratory, not evidence of real-world
accuracy. Cases with missing lawyer attribution, missing Justice source data,
or absent relevance/reference labels remain explicitly unscored rather than
receiving fabricated metrics. Install backend requirements first if needed:

```powershell
python -m pip install -r backend/requirements.txt
```

Lawyer case-duration and Court/Admin regression analysis compare Random Forest
and Gradient Boosting candidates with a median-prediction baseline, using
training-only cross-validated MAE or a provided validation partition when the
dataset includes train/validation/test splits. The test partition is reserved
for final evaluation. Regression quality is not classification accuracy, and
these generated or unverified datasets do not establish real-world
performance. Candidate selection in the Court/Admin analysis is performed on
demand and does not persist a newly trained model.
Admin does not have a separate supervised prediction model; its dataset
analytics endpoint uses the Court analysis suite.

Omit `--as-of-date` to use the current date. Compatible case CSVs can be
combined by repeating `--input <path>`; duplicate IDs with conflicting records
are excluded rather than selected arbitrarily. The duration model derives days
from filing and decision/disposal dates and excludes decision dates after the
training as-of date. Its inputs omit decision/disposal dates, status, duration,
hearings, and other post-filing fields.

The supplied case file's provenance is not independently verified, so reported
metrics are exploratory, not validated real-world court performance. The
category classifier reports held-out metrics and is marked experimental if it
does not beat a majority-class baseline. Outcome prediction is disabled because
the status and resolution labels conflict; only observed outcome counts are
reported. This pipeline writes exploratory aggregate evaluation artifacts only.
The authenticated Lawyer prediction endpoints do not load these shared artifacts;
they use the same specialization-matched historical examples shown for the
profile in My Cases.

### Local development lawyer accounts

The 100 sample lawyer profiles can be given local development login accounts
without changing their sample/demo status. The seeder uses the existing
`auth_users` table and password hash, links each account through
`lawyers.auth_user_id`, and refuses to run unless `APP_ENV=development` and the
configured database is local MySQL with a `_dev` or `_development` name. The
requested initial password is shared across these demo accounts and should
never be used outside local development.

```powershell
Set-Location C:\Projects\integrated-legal-assistance\backend
python -m app.scripts.seed_lawyer_accounts
```

The command is idempotent and never replaces an existing password. It writes
the requested plaintext credential list to the repository-root
`lawyer_login_credentials.csv`, which is ignored by Git. Keep that file local
and delete it when it is no longer needed. Re-running the seeder only lists the
initial password for accounts whose stored hash still verifies against it.

### Local development client accounts and consultations

The client seeder creates one local public-user account for each of the 108
active lawyer profiles, with one pending consultation request and one accepted
consultation that appears as an ongoing case. It does not modify Court-uploaded
case records. The command is restricted to a local development MySQL database
and does not replace existing credentials.

```powershell
Set-Location C:\Projects\integrated-legal-assistance\backend
python -m app.scripts.seed_client_consultations
```

The requested shared password is `123#legal`. Login details are written to
the repository-root `client_login_credentials.csv`, which is ignored by Git;
keep it local and delete it when it is no longer needed.

### Lawyer analytics, personalized predictions, and ranking

The Lawyer Dashboard and My Cases page use the full historical dataset for
analytics and show up to 10 underlying records in My Cases. Exact specialization
categories are preferred; broad civil practice uses related civil categories,
and profiles without a matching category use clearly labeled general historical
context. These shared records are not verified cases handled by that lawyer.
Duration predictions use resolved rows with valid dates. Approved Court-linked
cases are not mixed into this model data.

### Public legal document retrieval

The public-user legal retrieval service uses a pinned KanoonGPT corpus revision
and a pinned CPU sentence-embedding model. The backend container workflow
builds and caches the processed SQLite document store, packages it with the
FAISS index, and downloads the pinned model into the image so retrieval works
without runtime model downloads. The image smoke test performs an actual
retrieval query. The corpus does not provide verified official-source URLs, so
retrieved material is informational and is not an authoritative citation or
legal advice.

### Production Gemini authentication

The Gemini Enterprise Agent Platform client uses Google Application Default
Credentials are obtained with Google Workload Identity Federation from the
Container App's system-assigned managed identity; no service-account key or
credential file is needed. The Gemini Developer API continues to use
`GEMINI_API_KEY`, but Google's supported-region list does not include Hong Kong,
the physical location of Azure East Asia, so that provider is not suitable for
the current backend region.

Lawyers can add self-reported cases in My Cases manually or by importing CSV,
XLS, or XLSX files (up to 50 MB). Imports use the court dataset field mapping
and validation flow and link each case to the authenticated lawyer. Uploaded
cases appear in that lawyer's case list and personal analytics while pending
review; pending uploads are not included in shared lawyer-caseload reporting.
After administrator approval, the linked cases can contribute to shared lawyer
caseload reporting. Lawyer uploads do not create or modify operational court
case records. Each case also has a private workflow stage (Pending, In review,
Accepted, or Closed); changing that stage does not change the dataset's
administrator approval status. Lawyers can permanently delete their own uploaded
dataset, including all its case rows and stored files.

Backend containers apply the additive, repeatable
`database/migrations/011_lawyer_case_workflow_stage.sql` change before startup,
adding only the `uploaded_case_statuses.workflow_stage` column when it is
missing.

Lawyer directory ranks are shared across accounts and use reported experience,
completed consultations, and client ratings; profile-match preferences no longer
determine a lawyer's rank. The performance score weights experience (up to 30
years) at 20%, completed consultations (up to 50) at 30%, and client ratings at
50%; ratings use a five-review, 3.5-star prior to reduce the impact of very small
samples. The client dashboard asks for a one-time rating after a lawyer marks a
consultation completed. Backend containers apply both repeatable schema
migrations before Uvicorn starts. The model-validated `lawyer_feedback`
migration creates no other tables and fails before serving traffic if another
required SQLAlchemy model table is missing or the existing `lawyer_feedback` schema
differs from its model. Its additive SQL equivalent is
`database/migrations/012_lawyer_feedback.sql` for manual database administration.

Lawyer accounts can create a professional directory profile by saving the
profile after registration. Profiles may identify as a practicing lawyer,
junior lawyer, or intern; junior and intern profiles must list a supervisor.
Apply `database/migrations/013_junior_lawyer_profiles.sql` before deploying
these fields. Recommendation logic surfaces them only for simple paperwork
tasks such as notary-registration application support, and clearly labels the
supervisor details as self-reported. It does not recommend interns for complex
matters or present them as authorized to notarize documents or represent clients
independently. No placeholder profiles are generated when none exist.

For local presentation testing, an update-only command can refresh the existing
junior and intern profiles with a supervisor who already has an active licensed
profile. It does not create accounts or profiles, is restricted to a local
development MySQL database, and keeps those records unavailable for consultation.

```powershell
Set-Location C:\Projects\integrated-legal-assistance\backend
python -m app.scripts.update_junior_presentation_profiles
```

The separate offline pipeline below still processes the shared historical
dataset for exploratory evaluation; its artifacts do not feed a lawyer's
dashboard:

```powershell
Set-Location C:\Projects\integrated-legal-assistance\backend
python -m app.lawyer.ml.train_models --as-of-date 2026-11-10
python -m unittest tests.test_lawyer_analytics tests.test_lawyer_ml
```

Authenticated API routes include `/api/v1/lawyer/analytics/overview`,
`/analytics/case-trends`, `/analytics/case-categories`,
`/analytics/hearing-trends`, `/analytics/model-metrics`,
`/api/v1/lawyer/predict/case-duration`,
`/api/v1/lawyer/predict/case-category`, and `/api/v1/lawyer/ranking`.
Dashboard case-statistics endpoints, `/api/v1/lawyer/ml/my-case-history`, and
the prediction endpoints use all records in the profile's stated historical
context, not just the 10 displayed records. When no exact category is available,
the context is general and the dashboard identifies it as such. The API reports
model limitations rather than returning fabricated predictions. Duration
estimates, when supported, are exploratory, not guaranteed timelines.

The historical sample source has no lawyer-case links or named court field.
Hearing trends group cumulative hearing counts for the displayed examples by
last-hearing month; court distributions use court type. Lawyer ranking uses exact
specialization and location matches; experience remains excluded because the
database does not verify it. Source provenance is not independently verified,
so shared historical statistics and model results are exploratory.

### Historical case examples

The Lawyer **My Cases** page displays historical examples matched to the
profile specialization. Dashboard analytics and duration estimates use all
matching examples; the Random Forest classifier predicts the dataset's
subcategory labels because the broad category is constant after specialization
filtering. These shared records are not verified cases handled by that lawyer.
Civil Law, Constitutional Law, and Immigration Law have no exact category in
the source dataset.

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
six profiles seeded by migration 004 are legacy demo rows. Migration 009 and
the accompanying import supersede them in public listings without deleting
or overwriting those rows.

Profile information is persisted on the authenticated account with the additive
`database/migrations/005_profile_storage.sql` migration. Back up the database
and inspect `information_schema.columns` for the target columns on both
`auth_users` and `users` before applying it once. The migration is not run by
the application or tests.

Lawyer directory ownership and profile photos use the additive
`database/migrations/006_lawyer_profiles.sql` migration. Apply it after the
lawyer and authentication tables exist, and only once. It adds a nullable,
unique link from a lawyer directory record to an `auth_users` lawyer account
and a stored-photo filename. Administrators link active, non-demo directory
records to lawyer accounts in the admin dashboard; a linked lawyer can then
edit the directory details and upload or remove a JPEG, PNG, or WebP portrait
up to 5 MB. Lawyer accounts can also create their own directory profile by
saving their professional profile after registration. Locally, photo files are
stored under the repository's non-public `private_storage/lawyer_photos`
directory. For Azure Container Apps, configure
`LAWYER_PHOTO_STORAGE_ACCOUNT_URL` and `LAWYER_PHOTO_STORAGE_CONTAINER` for a
private Blob container, set `LAWYER_PHOTO_STORAGE_AUTH=managed_identity`, and
assign the Container App's system identity `Storage Blob Data Contributor`
access scoped to that container. This avoids a storage key or SAS secret. The
legacy `LAWYER_PHOTO_STORAGE_AUTH=sas` mode remains supported for deployments
without managed identity; in that case, keep a container-scoped SAS in an Azure
Container App secret and rotate it before expiry. Never put storage keys or SAS
values in source control, plain application settings, or frontend code. The public
lawyer-photo endpoint streams images from the configured store, and the public
directory and legal-query recommendations return the photo URL when a profile
has one.

The local seeded lawyer profiles use unique 256x256 AI-generated demo portraits
from [Generated Photos](https://generated.photos). The portraits are fictional
and do not identify the listed lawyers. The local demo displays the required
attribution and keeps the image files and source manifest under the ignored
`private_storage/lawyer_photos` directory. Generated Photos' free personal-use
terms do not authorize commercial use; obtain an appropriate commercial
license before deploying these portraits in a public or commercial service.

The 100 supplied sample lawyer profiles use the additive
`database/migrations/009_sample_lawyer_source_ids.sql` migration to preserve
their stable `L001`–`L100` IDs without replacing existing lawyer rows. Back up
the `lawyers` table, confirm `source_lawyer_id` does not already exist, then
apply the migration once. Import the records with
`python -m app.scripts.import_sample_lawyers` from the backend directory. The
import is idempotent and creates only sample/demo directory records; it never
creates login accounts or links profiles to authenticated lawyers. The old
unkeyed demo profiles remain stored but are omitted from public listings after
the keyed sample dataset is present. Every imported profile is labeled sample
data and explicitly not a verified advocate.

Dataset uploader ownership and approval metadata use the additive
`database/migrations/007_dataset_ownership.sql` migration. Back up the database
and inspect `information_schema.columns` for `uploaded_by_id`, `uploaded_at`,
`source_type`, and `processing_status` on `dataset_uploads` before applying it
once. This migration backfills uploader IDs by matching existing dataset
uploader emails to `auth_users`; unresolved legacy uploader IDs remain null.
The migration is not run by the application or tests. Admin dataset approvals
and notifications require these columns.

Uploaded dataset case status and explicit User/Lawyer links use the additive
`database/migrations/008_uploaded_case_statuses.sql` migration. Back up the
database, confirm `uploaded_case_statuses` does not already exist, and apply it
once after migration 007 and after `dataset_uploads` and `auth_users` exist.
The migration is not run by the application or tests. Until it is applied,
uploaded-case linking, completion, and linked-account status views are
unavailable.

Uploaded-case status transitions, status provenance, disposal remarks, and the
audit-backed status history use the existing `uploaded_case_statuses` and
`admin_audit_logs` tables. Apply
`database/migrations/010_uploaded_case_status_remarks.sql` after migration 008.
The migration safely adds missing remarks and provenance columns and normalizes
legacy `in_progress` statuses to `ongoing`. Ingestion distinguishes source
statuses, disposal-date inference, defaulted Pending statuses, and unverified
historical statuses; staff corrections are recorded as manual verification.
The migration is not run by the application or tests. Uploaded and manually
registered cases remain separate; the Court Analytics status distribution
deduplicates on court and case number and reports unverified legacy statuses
separately.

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
For legal chat, set `GEMINI_API_KEY` in the project-root `.env`. The API key is
used only by FastAPI and must never be added to frontend environment variables:

```powershell
# Terminal 1
Set-Location C:\Projects\integrated-legal-assistance\backend
python -m uvicorn app.main:app --reload

# Terminal 2
Set-Location C:\Projects\integrated-legal-assistance\frontend
npm run dev
```

Verify Gemini configuration and model access from the FastAPI host with
`http://127.0.0.1:8000/api/v1/legal-chat/health`; the endpoint must report
`"status":"healthy"` before testing legal chat.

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

The Admin **Analytics** tab also reports lawyer-by-lawyer caseloads from
approved, valid uploaded records explicitly linked to an active lawyer account,
deduplicating repeated case numbers per lawyer. It includes case details with
an all-cases/pending-only view. Accepted and completed consultations are
reported separately. The same shared, specialization-matched historical
examples shown in Lawyer My Cases are also displayed in a separate Admin table
that can be filtered by lawyer profile and pending status. The sample counts and
rows are not verified lawyer assignments and are excluded from lawyer-linked
case totals and analytics. A separate chart set summarizes those same sample
rows by filing/disposal month, category, court type, status, and valid duration;
the existing live Court-case charts remain separate.

### Format-independent dataset ingestion

The court workspace's dataset ingestion flow detects and validates CSV, XLS,
XLSX, JSON, XML, TXT, and PDF content. Detection uses file signatures and
content parsing; the extension is only a hint. Uploads are limited to 1 GiB,
200,000 records, 250 columns, and bounded workbook/PDF expansion. CSV uploads
are parsed without first decoding an extra full-file text copy. XLS uses
`xlrd`, XLSX uses `openpyxl`, XML parsing rejects unsafe entities, and PDF
extraction uses `pdfplumber`. Text-only PDFs are supported; scanned-image OCR
is not performed.

The flow is **Detect format and preview → review or correct field mappings →
revalidate → import and submit for administrator approval**. The server
preserves the uploaded bytes and stores a separate canonical CSV representation
for structured data. Each dataset's existing `validation_report` metadata
includes the detected schema and format, source SHA-256, field mappings,
missing-value and duplicate counts, invalid row numbers, warnings,
transformations, and approval/processing state. The uploader or an
administrator can download the JSON ingestion report.
Administrators can archive approved or rejected datasets; archival removes the
dataset from staff analytics while retaining its original upload, canonical
representation, report metadata, and audit event. Pending datasets must first
complete their approval review.

Domain choices are court cases, historical cases, lawyer profiles, public
legal queries, and legal documents. Case fields such as `case_no`,
`registration_date`, and `judgment_date` can map to canonical field names.
Single unambiguous aliases are suggested; ambiguous required fields must be
selected by the uploader. Court case datasets use the existing validation
rules and, after administrator approval, the canonical representation feeds
the existing uploaded-dataset descriptive analytics. Lawyer profiles,
public queries, and legal documents are stored in their own normalized domain
schemas, but importing them does not create lawyer accounts, retrain a model,
or update the live RAG index. Their algorithm-specific preprocessing and
authorization remain separate. Statistical outliers are warnings, not silent
row removals; invalid rows remain visible in the report and prevent approval.

Deterministic multi-format demo fixtures are generated with
`python scripts\create_ingestion_samples.py` from the backend directory. All
fixture records are marked as DEMO DATA and are not real cases or users.

The Court Dashboard's live filing chart is a database aggregate, not a
forecast. It does not currently run or display historical K-Means results:
the referenced `datasets/court/cleaned/justice_2018_training_candidate.csv`
source is not present in this checkout, so unreproducible cluster counts are
not shown. Court model scripts and artifacts are not wired into the live
dashboard.

## NLP legal-query classification

The public user layer exposes `POST /api/v1/legal-query/classify` without
requiring authentication. Classification first checks curated English and
selected Indic-language keywords. Otherwise, English questions use a local
scikit-learn pipeline with word/bigram TF-IDF features and Logistic Regression.
For selected non-English languages, curated keyword matches are handled
locally; otherwise, native-script questions are translated to English with
the configured Gemini model before classification. Keyword matches do not
include a model confidence score; the model's probability is not a measure of
real-world accuracy. The frontend waits until the question has been idle for
650 ms and lets users change the category before requesting the existing
Gemini legal response.

The classifier's current training data is
`datasets/processed/public_user/legal_query_classification_augmented.csv`,
which combines the original starter examples with supplied generated examples
and removes exact duplicate questions. All rows are synthetic and
unverified—not real-world data or legal advice. The original
`datasets/legal_query_classification.csv` remains as the starter set. The
augmented data demonstrates the pipeline but does not establish production
accuracy; add reviewed, privacy-safe real questions before relying on the
model with real users.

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
existing authenticated `/api/v1/legal-chat` route calls Gemini and saves
one `legal_queries` row after a successful answer, using the authenticated
user ID and the final category chosen in the UI. Unauthenticated legal chat
requests remain supported and do not write query records; the existing schema
is reused.

The intent classifier is also an experimental TF-IDF + Logistic Regression
pipeline. Its manually authored synthetic seed set contains 80 examples
(20 per intent); it is not representative of actual user requests. The current
intent artifact flags low or closely scored predictions for user review, and
the interface lets users choose legal information, lawyer search, consultation,
or general assistance rather than silently routing an uncertain prediction.
Selected non-English intent requests are translated to English through the
configured Gemini model before classification. Translation and model
scores are not calibrated or guaranteed to preserve every nuance; collect
human-labeled, consented examples and evaluate them separately before relying
on these predictions.
The current fixed-seed held-out split scored 19/20 (95%) on these synthetic
examples; that small result is not a real-user accuracy estimate. The run is
recorded in `backend/reports/public_user/intent/`.

### Gemini and browser-to-backend configuration

The legal chat and text translation services make requests from FastAPI, not
from the browser. Configure the Gemini API key and model in the project-root
backend environment:

```text
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_API_PROVIDER=developer
```

`gemini-3.5-flash-lite` is listed in Google's public Gemini API model catalog
and is the configured low-latency model for legal chat and translations.
`GET /api/v1/legal-chat/health` checks the configured key and model access from
the FastAPI host. Access can still depend on the API key's project, region and
quota. Keep the key out of source control and frontend settings; restart
FastAPI after changing backend environment variables. A local model server is
not required.

The Gemini Developer API is not available from every deployment location. For
the Gemini Enterprise Agent Platform, set `GEMINI_API_PROVIDER=agent_platform`,
`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION=asia-south1`, and
`GOOGLE_WORKLOAD_IDENTITY_PROVIDER=//iam.googleapis.com/projects/893919416599/locations/global/workloadIdentityPools/nyayamarga-azure-pool/providers/nyayamarga-azure-provider`
and `AZURE_WIF_RESOURCE=api://fd2ca099-fb69-4da9-bed3-889b9f79974d`. In Azure
Container Apps, `IDENTITY_ENDPOINT` and `IDENTITY_HEADER` are supplied by the
platform; do not set or copy these values into source control. Enable the
Container App's system-assigned managed identity, configure the existing
Google OIDC provider to trust it, and grant the federated principal access to
Vertex AI in the target project. The backend creates a supported
external-account credential configuration in memory and exchanges short-lived
Azure tokens with Google STS; no `GOOGLE_APPLICATION_CREDENTIALS` file or
`GEMINI_API_KEY` is used in this mode.
The `asia-south1` regional endpoint processes requests in India. The project
needs billing, the Gemini Platform API, and the Agent Platform User role.
Regional GenerateContent is used in this mode; the Interactions API requires a
global, US, or EU endpoint and the global endpoint does not guarantee
processing location or data residency.

The frontend reads `VITE_API_BASE_URL` through the public-user API helper. If
the frontend and API are reverse-proxied at the same origin, leave it unset.
For separate hosts, set it at frontend build time to a browser-reachable
FastAPI URL and configure backend `CORS_ORIGINS` for the frontend origin. Do
not set the browser API URL to `127.0.0.1` when users open the site from other
devices, because that address would refer to each user's own device.

For non-English legal chat, the selected language question is translated to
English for the existing local English sentence-embedding retrieval. The
retrieved context is sent to Gemini for an English draft, which is then
translated to the selected language. Retrieved source records and their
provenance metadata remain separate and unchanged. The floating assistant
uses the same chat endpoint, retains the conversation in the browser, and
sends at most its eight most recent plain-text turns as context. No chat
history is persisted by this workflow.

The augmented dataset has 684 unique exact question strings (97–98 per
category). With a stratified 75/25 split and random seed 42, its held-out
metrics are **97.08% accuracy**, **97.21% macro precision**, **97.05% macro
recall**, and **97.06% macro F1** on 171 questions. The 3-fold training-only
cross-validation macro F1 is **94.37%**. The report and confusion matrix are
written under `backend/reports/public_user/classification/`. These are
synthetic, exploratory results; paraphrase/template similarity may remain
between partitions, so they do not estimate real-world performance.
Logistic Regression `predict_proba` values are not calibrated estimates of
real-world correctness. The UI flags low probabilities or close class scores
for review.
The current review flag is raised below a 0.40 top-class probability or a
0.08 margin between the two top categories; users can still change the category.

### Lawyer recommendations and consultations

After a legal-chat answer, the Public User flow requests task-aware matches
from the authenticated `GET /api/v1/lawyers/recommendations` endpoint. The
existing TF-IDF + Logistic Regression classifier supplies the legal category;
rule-based task extraction recognizes rental agreement, affidavit and legal
notice drafting, document review, property disputes, employment complaints,
and consumer complaints. Category confidence and uncertainty are returned.
Family property/ancestral-property questions are recognized as property-rights
issues. Unsupported task wording falls back to matching the selected legal
category; uncertain classifier results still ask the user to confirm the
category. Complexity is inferred from task type and explicit case-escalation
markers, not from legal category alone.

The base ranking weights are configurable in
`backend/app/user/lawyer_recommendation_routes.py`: task relevance 30%,
specialization 20%, task-relative experience 15%, budget 10%, availability
10%, location 10%, and language 5%. Factors with no available data are omitted
and the remaining weights are normalized. Task relevance requires a structured
service/practice-area value. For fair junior visibility, the experience-fit
factor targets 3 listed years for routine tasks, 8 for moderate tasks, and 15
for complex tasks, with the fit decreasing with distance from that reference.
Task-specific experience is preferred when recorded; otherwise overall listed
experience is used and explicitly labeled as not task-specific. Seniority is
not a tie-breaker by default. Selecting one of the listed budget options also
filters recommendations by listed experience: ₹500 selects 1–3 years, ₹750
selects 4–6, ₹1,000 selects 7–10, and each subsequent ₹250 tier selects the
next three-year band through ₹2,250 selecting 23–25 years. If task-specific
experience is recorded, it is used for this filter; otherwise the profile's
overall listed experience is used. Within the selected experience band, profiles
whose listed consultation fee fits the budget are prioritized before the
task-aware score. Each returned lawyer includes the score and factor breakdown.

Before ranking, inactive profiles and unlinked demo profiles are excluded; a
linked account must be active and have the lawyer role. Active imported sample
directory profiles are included when the public directory itself exposes them,
but are labeled as sample/not verified in both the cards and response. Real
directory profiles can also be shown when professional
qualification/authorization verification is not represented in the schema;
the UI warns users to check credentials before engagement. Notarization remains
a separate service and is not recommended without explicit notary-authority
evidence. Recommendations do not expose contact details. Selecting **Request
Consultation** continues to use the existing `/api/v1/consultations` flow.

Run backend tests from `backend` with `python -m unittest discover -s tests`,
and frontend tests from `frontend` with `npm test`. Frontend lint/build checks
are `npm run lint` and `npm run build`.
