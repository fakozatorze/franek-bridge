FROM python:3.13-slim
RUN pip install --no-cache-dir google-auth requests cryptography PyYAML 'websockets>=15,<17'
COPY *.py /
CMD ["python", "-u", "/guardian.py"]
