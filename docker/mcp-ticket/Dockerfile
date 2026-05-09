FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_TICKET_PORT=8103
EXPOSE 8103
CMD ["python", "-m", "mcp_servers.ticket.server"]
