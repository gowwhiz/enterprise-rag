FROM python:3.12-slim AS core
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 kestrel
COPY requirements*.txt ./
RUN python -m pip install --no-cache-dir -r requirements-services.txt
COPY app ./app
COPY corpus ./corpus
COPY benchmarks ./benchmarks
RUN mkdir -p data models && chown -R kestrel:kestrel data models
USER kestrel
RUN python -m app.models
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]

FROM core AS generative
USER root
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake ninja-build \
    && CMAKE_BUILD_PARALLEL_LEVEL=2 CMAKE_ARGS="-DGGML_NATIVE=OFF" python -m pip install --no-cache-dir llama-cpp-python==0.3.16 \
    && rm -rf /var/lib/apt/lists/*
USER kestrel
RUN python -m app.local_model
ENV RAG_GGUF=/srv/models/qwen15.gguf

FROM core AS default
