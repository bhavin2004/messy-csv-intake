FROM python:3.12-slim
WORKDIR /app
COPY cleaner.py server.py sample_messy.csv ./
EXPOSE 8000
CMD ["python3", "server.py"]
