"""Client HTTP partagé, à la place de `httpx.get` / `httpx.post`.

`httpx.get(...)` construit un client neuf à chaque appel (contexte TLS, pool) : ~10 ms de CPU, et bien pire en
parallèle (31 statuts du Hub : 1,4 s contre 45 ms avec un client partagé). Ce module garde la même interface :
un module fait `from . import httpclient as httpx` et ses `httpx.get`, `httpx.post`, `httpx.HTTPError`… marchent tels
quels (les tests qui remplacent `module.httpx.get` aussi).

Le client partagé ne garde aucun cookie (politique qui les refuse tous) : chaque appel se comporte comme un
`httpx.get` isolé. `httpx.Client` est sûr entre threads.
"""

from __future__ import annotations

from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx as _httpx
from httpx import *

_client = _httpx.Client(
    cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])),
    limits=_httpx.Limits(max_connections=64, max_keepalive_connections=32, keepalive_expiry=30),
)


def get(url, **kw) -> _httpx.Response:
    return _client.get(url, **kw)


def post(url, **kw) -> _httpx.Response:
    return _client.post(url, **kw)


def request(method: str, url, **kw) -> _httpx.Response:
    return _client.request(method, url, **kw)
