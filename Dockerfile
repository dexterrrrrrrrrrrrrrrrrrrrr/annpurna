FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    INSTANCE_PATH=/data DATABASE=/data/annapurna.sqlite
WORKDIR /app
COPY requirements-lock.txt requirements-deploy.txt ./
RUN pip install --no-cache-dir -r requirements-deploy.txt \
    && groupadd --gid 10001 annapurna \
    && useradd --uid 10001 --gid annapurna --no-create-home annapurna \
    && mkdir /data && chown annapurna:annapurna /data
COPY --chown=annapurna:annapurna annapurna ./annapurna
COPY --chown=annapurna:annapurna run.py gunicorn.conf.py ./
USER annapurna
EXPOSE 5055
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5055/api/health', timeout=3)"
CMD ["gunicorn", "-c", "gunicorn.conf.py", "run:app"]
