FROM python:3.13-slim
WORKDIR /opt/franek
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY *.py ./
RUN python -c "import requests, yaml, websockets.sync.client, google.oauth2.service_account, google.auth.transport.requests, panel, guardian, admin, controls, vault, jobs, channel"
CMD ["python", "-u", "guardian.py"]
