"""Caché L1 en proceso para filas JSON grandes guardadas en Neon.

Objetivo: reducir la transferencia de red Neon -> Render (cuota mensual de 5 GB en el plan gratuito).
Las filas pesadas (`company_data.raw_facts`, `company_market_cache.market_data`) se descargaban completas
en cada request. Ahora se descargan una sola vez y las siguientes lecturas solo consultan una marca
liviana (`last_updated`) para verificar que el dato sigue vigente.

Garantía de calidad de datos: la entrada solo se reutiliza si la marca (`stamp`) coincide exactamente con la
que hay en la base. Si otro proceso o un refresco modifica la fila, la marca cambia y se vuelve a leer de Neon.

Se guarda JSON comprimido con zlib (típicamente 8-12x menos memoria que el objeto Python) con un tope total de
bytes y expulsión LRU, para no comprometer los 512 MB del plan gratuito de Render.
"""
from __future__ import annotations

import json
import threading
import zlib
from collections import OrderedDict
from typing import Any

DEFAULT_MAX_BYTES = 32 * 1024 * 1024  # memoria comprimida máxima por caché
MAX_ITEM_RAW_BYTES = 40 * 1024 * 1024  # no se cachean objetos individuales más grandes que esto

_REGISTRY: list["CompressedRowCache"] = []


class CompressedRowCache:
    def __init__(self, name: str, max_bytes: int = DEFAULT_MAX_BYTES) -> None:
        self.name = name
        self.max_bytes = max_bytes
        self._data: "OrderedDict[str, tuple[Any, bytes]]" = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        _REGISTRY.append(self)

    def get(self, key: str, stamp: Any) -> Any | None:
        """Devuelve el objeto cacheado solo si la marca coincide; si no, None."""
        if stamp is None:
            return None
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                self.misses += 1
                return None
            cached_stamp, blob = entry
            if cached_stamp != stamp:
                self._drop_locked(key)
                self.misses += 1
                return None
            self._data.move_to_end(key)
        try:
            obj = json.loads(zlib.decompress(blob))
        except Exception:
            self.invalidate(key)
            return None
        self.hits += 1
        return obj

    def put(self, key: str, stamp: Any, obj: Any) -> bool:
        """Guarda obj (debe ser serializable a JSON). Devuelve False si no se pudo cachear."""
        if stamp is None:
            return False
        try:
            raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError):
            return False
        if len(raw) > MAX_ITEM_RAW_BYTES:
            return False
        blob = zlib.compress(raw, 1)
        if len(blob) > self.max_bytes:
            return False
        with self._lock:
            self._drop_locked(key)
            self._data[key] = (stamp, blob)
            self._bytes += len(blob)
            while self._bytes > self.max_bytes and self._data:
                oldest = next(iter(self._data))
                self._drop_locked(oldest)
        return True

    def invalidate(self, key: str) -> None:
        with self._lock:
            self._drop_locked(key)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._bytes = 0
            self.hits = 0
            self.misses = 0

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "entries": len(self._data),
                "compressed_bytes": self._bytes,
                "hits": self.hits,
                "misses": self.misses,
            }

    def _drop_locked(self, key: str) -> None:
        entry = self._data.pop(key, None)
        if entry is not None:
            self._bytes -= len(entry[1])


def clear_all_row_caches() -> None:
    for cache in _REGISTRY:
        cache.clear()


def all_row_cache_stats() -> list[dict[str, Any]]:
    return [c.stats() for c in _REGISTRY]
