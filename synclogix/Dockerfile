FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ .
COPY palette/ /tmp/palette/
RUN python -c "import tarfile; t=tarfile.open('/app/node-red-contrib-synclogix-0.9.3.tgz','w:gz'); t.add('/tmp/palette',arcname='package'); t.close()" && rm -rf /tmp/palette
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "main.py"]
