FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV DATA_DIR=/srv/data RESULTS_DIR=/srv/results PORT=8000
EXPOSE 8000
# one worker: sessions and rate limits are kept in memory
CMD ["sh", "-c", "python scripts/fetch_data.py && uvicorn app.server:app --host 0.0.0.0 --port ${PORT} --workers 1"]
