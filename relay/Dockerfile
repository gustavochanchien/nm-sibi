FROM python:3.12-slim

WORKDIR /app

COPY relay/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY harvester/parsers.py ./harvester/parsers.py
COPY public/data/ibisq_schemas.json ./public/data/ibisq_schemas.json
COPY public/data/nm_geo.json ./public/data/nm_geo.json
COPY public/data/external_workforce.json ./public/data/external_workforce.json
COPY relay/external.py ./relay/external.py
COPY relay/app.py ./relay/app.py

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV PORT=8080

CMD ["sh", "-c", "uvicorn relay.app:app --host 0.0.0.0 --port ${PORT} --workers 1"]
