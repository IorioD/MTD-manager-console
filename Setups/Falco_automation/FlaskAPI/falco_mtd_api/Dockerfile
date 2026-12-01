FROM python:3.11-slim

WORKDIR /app

# Installa dipendenze
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia codice e modello
COPY app.py .
COPY data/ ./data/

RUN mkdir -p /app/db

# Porta esposta
EXPOSE 8080

# Avvio
CMD ["python", "app.py"]
