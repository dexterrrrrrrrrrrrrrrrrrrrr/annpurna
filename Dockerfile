FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data HOST=0.0.0.0 PORT=5055
WORKDIR /app
COPY requirements-lock.txt .
RUN pip install --no-cache-dir -r requirements-lock.txt && useradd -u 10001 app && mkdir /data && chown app /data
COPY desurplus ./desurplus
COPY run.py ./
USER app
EXPOSE 5055
CMD ["python", "run.py"]
