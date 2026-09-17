FROM python:3.11-slim

WORKDIR /code

COPY pyproject.toml ./

RUN pip install --no-cache-dir .

COPY main.py ./

CMD ["python", "main.py", "start"]