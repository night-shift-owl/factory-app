FROM python:3.13-alpine
RUN apk add --no-cache postgresql-client git curl
CMD ["sh", "-c", "while true; do python3 /hub/scripts/ns.py status || true; python3 /hub/scripts/ns.py report >/dev/null 2>&1 || true; python3 /opt/nightshift/tools/harvest.py || true; sleep ${STATUS_INTERVAL:-60}; done"]
