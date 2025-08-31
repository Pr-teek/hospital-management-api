FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py seed.py ./
COPY templates ./templates

EXPOSE 5000

# Create data directory for persistent SQLite database
RUN mkdir -p /app/data
VOLUME /app/data

# Set working directory for data
WORKDIR /app

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:5000/health || exit 1

# Start command - initialize database, then seed, then start server
CMD ["sh", "-c", "python -c \"from app import init_database; init_database()\" && python seed.py && gunicorn -b 0.0.0.0:5000 app:app"]




