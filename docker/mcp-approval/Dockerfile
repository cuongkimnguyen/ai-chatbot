FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_APPROVAL_PORT=8104
EXPOSE 8104
CMD ["python", "-m", "mcp_servers.approval.server"]
