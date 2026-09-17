# Iteration 1: slim, dev-friendly. Heavy ML deps live in later stage images.
FROM python:3.11-slim
WORKDIR /code
COPY pyproject.toml ./
RUN pip install --no-cache-dir -e .[dev]
COPY app ./app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
