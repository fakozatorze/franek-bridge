"""Bounded backoff exclusively for idempotent cloud reads."""
import time
import requests


def get(client,*args,**kwargs):
    for attempt in range(3):
        delay = 2**attempt
        try:
            response = client.get(*args,**kwargs)
            if attempt==2 or response.status_code not in (429,500,502,503,504):
                return response
            header = str(response.headers.get('Retry-After',''))
            if header.isdecimal():
                if len(header)>2 or int(header)>15:
                    return response
                delay = max(delay,int(header))
            response.close()
        except (requests.Timeout,requests.ConnectionError):
            if attempt==2:
                raise
        time.sleep(delay)
