FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
# CPU build of PyTorch: much smaller than the default CUDA one.
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu
COPY ai-engine/requirements.txt /srv/ai-engine/
RUN pip install --no-cache-dir -r /srv/ai-engine/requirements.txt
COPY backend /srv/backend
COPY ai-engine /srv/ai-engine
# Model weights are downloaded here on the first video and kept in a volume.
WORKDIR /models
CMD ["python", "-u", "/srv/ai-engine/worker.py"]
