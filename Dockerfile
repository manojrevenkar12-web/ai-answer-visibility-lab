FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e .
COPY configs ./configs
COPY results ./results
EXPOSE 8080
USER nobody
CMD ["uvicorn", "aavl.service.app:app", "--host", "0.0.0.0", "--port", "8080"]
