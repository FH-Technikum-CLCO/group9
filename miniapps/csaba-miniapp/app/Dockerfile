FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CLOUDBUDGET_STORAGE=azure \
    CLOUDBUDGET_DEMO=0

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py storage.py azure_storage.py ./
COPY static/ ./static/
COPY templates/ ./templates/

USER 10001:10001
EXPOSE 8000

CMD ["gunicorn", "--bind=0.0.0.0:8000", "--workers=1", "--threads=2", "--access-logfile=-", "--error-logfile=-", "app:create_app()"]
