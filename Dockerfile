FROM python:3.12-slim

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt-get/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY . .

# Static files collect
# Keys sirf is build step ke liye; chalte waqt asli keys environment se dein.
RUN DJANGO_SECRET_KEY=build-only-collectstatic-key DJANGO_SALT_KEY=build-only-collectstatic-salt \
    python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["gunicorn", "--bind", "0.0.0.0:8000", "P1.wsgi:application"]

