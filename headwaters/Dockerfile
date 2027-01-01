FROM python:3.12-slim
ENV OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py benchmark.json parameters.json ./
COPY reference reference
COPY golden golden
RUN python -m unittest -v
ENTRYPOINT ["python", "daily.py", "/data"]
