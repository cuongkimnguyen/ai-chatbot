FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
COPY data/ ./data/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_ADMIN_PORT=8106
EXPOSE 8106
CMD ["python", "-m", "mcp_servers.admin.server"]
