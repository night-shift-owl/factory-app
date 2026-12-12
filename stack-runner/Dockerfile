FROM docker:27-cli
RUN apk add --no-cache python3
COPY runner.py /app/
CMD ["python3", "-u", "/app/runner.py"]
