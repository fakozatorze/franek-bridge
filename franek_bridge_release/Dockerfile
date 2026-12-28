FROM python:3.13-slim
RUN pip install --no-cache-dir google-auth requests cryptography
COPY test.py /test.py
CMD ["python", "-u", "/test.py"]
