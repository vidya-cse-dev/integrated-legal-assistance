FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt

RUN apt-get update \
    && apt-get install --no-install-recommends -y libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch to avoid NVIDIA CUDA dependencies
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    torch

RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Keep the pinned embedding model in the image so retrieval works offline at runtime.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', revision='1110a243fdf4706b3f48f1d95db1a4f5529b4d41', device='cpu')"

COPY backend/ /app/backend/
COPY datasets/court/court_admin_historical_case_dataset.csv /app/datasets/court/
COPY datasets/processed/lawyer_ml/model_evaluation_report.json /app/datasets/processed/lawyer_ml/
COPY datasets/processed/public_user/kanoongpt-2076bfec32606be71d5d86d5964678b9ee5fac9a/ /app/datasets/processed/public_user/kanoongpt-2076bfec32606be71d5d86d5964678b9ee5fac9a/

RUN ln -s /app/backend/app /app/app \
    && mkdir -p /app/uploads/datasets /app/private_storage/lawyer_photos

WORKDIR /app/backend

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["sh", "-c", "if [ \"${MIGRATE_LAWYER_FEEDBACK_ON_START:-true}\" = \"true\" ]; then python -m app.scripts.migrate_uploaded_case_workflow_stage && python -m app.scripts.migrate_lawyer_feedback; fi; exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
