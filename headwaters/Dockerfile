FROM python:3.12-slim
ENV OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app/headwaters
COPY headwaters/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY headwaters/*.py headwaters/*.json ./
COPY headwaters/reference reference
COPY headwaters/golden golden
COPY headwaters/eagle eagle
COPY headwaters/roaring roaring
COPY headwaters/seeds seeds
COPY headwaters/fresh fresh
COPY headwaters/morning morning
COPY studies/calendar.json studies/paired.json studies/morning.json /app/studies/
RUN python -m unittest -v
ENTRYPOINT ["python", "daily.py", "/data"]
