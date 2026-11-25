FROM python:3.13-slim

# Show logs straight away, and skip writing .pyc files
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /code

# Copy only the requirements first. Docker can then reuse this slow step
# when only our own code has changed.
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY . .

# Avoid running the app as the root (administrator) user
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# Update the database tables, create the first accounts, then start the server
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app"]
