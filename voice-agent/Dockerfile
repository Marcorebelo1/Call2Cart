# Iteration 1: contracts only, no model weights baked in.
FROM python:3.11-slim
WORKDIR /code
COPY pyproject.toml ./
RUN pip install --no-cache-dir -e .[dev]
COPY agent ./agent
COPY integrations ./integrations
COPY main.py ./
CMD ["python", "main.py"]
