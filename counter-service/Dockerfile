FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
CMD ["gunicorn", "-w", "1", "-k", "eventlet", "--threads", "1", "-b", "0.0.0.0:5002", "--timeout", "120", "app:app"]
