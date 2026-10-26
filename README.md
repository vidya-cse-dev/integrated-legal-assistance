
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
`JWT_SECRET`:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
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

### Lawyer recommendations and consultations

After a successful legal-chat answer, the user layer requests matching records
from the authenticated `GET /api/v1/lawyers/recommendations?category=Property%20Law`
endpoint. It reads public profile fields from the existing `lawyers` table and
does not recommend the fictional profiles in the static lawyer-discovery demo.
Specializations are matched case-insensitively after trimming, using the
category aliases declared in
`backend/app/user/lawyer_recommendation_routes.py`. Matches are ranked by
verification, availability, experience, then name and ID; the response is
capped at 10. The project does not currently collect a city preference, so city
is displayed when present but is not used to rank.

An empty result contains an empty `lawyers` array and a clear message. Each
result provides `id`, `name`, `specialization`, `experience`, `city`,
`is_verified`, and `is_available`. The endpoint does not expose contact
details. Selecting **Request Consultation** passes the database lawyer ID to
the existing `/api/v1/consultations` submission flow; only submitting that
form creates a row in `consultation_requests`. The backend validates the
lawyer ID and derives the requesting user from the authenticated token. No
database migration is needed.

Run backend tests from `backend` with `python -m unittest discover -s tests`,
and frontend tests from `frontend` with `npm test`. Frontend lint/build checks
are `npm run lint` and `npm run build`.
