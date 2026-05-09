FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e "."
ENV PYTHONPATH=/app/src
ENV MCP_EMPLOYEE_PORT=8102
EXPOSE 8102
CMD ["python", "-m", "mcp_servers.employee.server"]
