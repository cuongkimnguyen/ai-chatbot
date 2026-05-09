FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_NOTIFY_PORT=8105
EXPOSE 8105
CMD ["python", "-m", "mcp_servers.notify.server"]
