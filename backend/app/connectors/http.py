import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential


class RateLimited(Exception):
    pass


def make_client(base_url: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(30, connect=10))


retrying = retry(
    retry=retry_if_exception_type((httpx.TransportError, RateLimited)),
    wait=wait_exponential(multiplier=1, min=1, max=30),
    stop=stop_after_attempt(5),
    reraise=True,
)


def raise_for_rate_limit(resp: httpx.Response) -> None:
    if resp.status_code == 429 or resp.status_code >= 500:
        raise RateLimited(f"{resp.status_code}: {resp.text[:200]}")
