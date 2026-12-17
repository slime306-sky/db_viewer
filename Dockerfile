FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir "psycopg[binary]>=3.2"
COPY app.py .

EXPOSE 8000
CMD ["python", "app.py"]
