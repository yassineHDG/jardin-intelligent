FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /workspace
COPY mlops/requirements.txt /tmp/ml-requirements.txt
RUN pip install --no-cache-dir -r /tmp/ml-requirements.txt
COPY mlops/ /workspace/mlops/
COPY data/zones.json /workspace/data/zones.json
RUN mkdir -p /workspace/mlops/dataset /workspace/mlops/artifacts /mlflow
EXPOSE 8000
CMD ["uvicorn","mlops.api:app","--host","0.0.0.0","--port","8000"]
