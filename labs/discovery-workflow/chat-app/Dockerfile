FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY orchestrator.py .
COPY orchestrator.html .
COPY catalog.json .

EXPOSE 8080

# Environment variables are set at Container App level:
#   APIM_GATEWAY_URL, APIM_API_KEY, AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_DEPLOYMENT
CMD ["python", "orchestrator.py"]
