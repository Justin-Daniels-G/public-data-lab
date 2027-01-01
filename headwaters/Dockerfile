FROM python:3.12-slim
ENV OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py *.json ./
COPY reference reference
COPY golden golden
COPY eagle eagle
COPY roaring roaring
RUN python -m unittest -v
ENTRYPOINT ["python", "daily.py", "/data"]
