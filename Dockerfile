FROM python:3.11-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
COPY . .
EXPOSE 24333
CMD ["python3", "-m", "trackproof", "--db", "/data/trackproof.sqlite3", "serve", "--host", "0.0.0.0"]
