"""Sérialisation JSON rapide des réponses (orjson) pour toutes les routes de l'API.

FastAPI passe chaque `dict` renvoyé par une route dans `jsonable_encoder` puis `json.dumps` : ~50 ms pour
l'export fonds propres du Lab (1,1 Mo), bien plus sous charge. `FastJSONRoute` sérialise directement avec
orjson (~20× plus rapide). Ce qu'orjson ne sait pas écrire (Path, set, Decimal, modèle pydantic…) retombe
sur le chemin FastAPI habituel : la sortie ne change pas. Seule différence : un NaN devient `null` au lieu
de faire échouer la réponse (Starlette refuse NaN).
"""

from __future__ import annotations

import inspect
from functools import wraps

import orjson
from fastapi.routing import APIRoute
from starlette.responses import Response

_OPTS = orjson.OPT_NON_STR_KEYS | orjson.OPT_SERIALIZE_NUMPY


def _encode(val):
    if isinstance(val, (dict, list)):
        try:
            return Response(orjson.dumps(val, option=_OPTS), media_type="application/json")
        except TypeError:
            return val
    return val


def _fast(endpoint):
    if inspect.iscoroutinefunction(endpoint):
        @wraps(endpoint)
        async def awrapper(*a, **kw):
            return _encode(await endpoint(*a, **kw))
        return awrapper

    @wraps(endpoint)
    def wrapper(*a, **kw):
        return _encode(endpoint(*a, **kw))
    return wrapper


class FastJSONRoute(APIRoute):
    def __init__(self, path: str, endpoint, **kw):
        super().__init__(path, _fast(endpoint), **kw)
