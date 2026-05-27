FROM python:3-slim
WORKDIR /app
COPY app.py .
EXPOSE 1928
CMD ["python3", "app.py"]
