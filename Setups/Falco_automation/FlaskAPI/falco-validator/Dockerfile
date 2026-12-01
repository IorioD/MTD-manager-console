FROM falcosecurity/falco-no-driver:latest
USER root
RUN apt-get update && apt-get install -y python3 python3-flask --no-install-recommends && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY validator.py .
EXPOSE 9090
USER falco
CMD ["python3", "validator.py"]
