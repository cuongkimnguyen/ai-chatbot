FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml ./
COPY src/ ./src/
COPY data/ ./data/

RUN pip install --no-cache-dir -e "."

ENV PYTHONPATH=/app/src
ENV MCP_KNOWLEDGE_PORT=8101

EXPOSE 8101

CMD ["python", "-m", "mcp_servers.knowledge.server"]
