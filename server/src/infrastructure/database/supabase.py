"""Centralized async Supabase PostgREST client shared across all agents."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from config import PlatformSettings, get_platform_settings
from infrastructure.exceptions import ConfigurationError, RepositoryError

logger = logging.getLogger(__name__)


class SupabaseRestClient:
    """Async Supabase PostgREST client with bounded retries and clean error mapping.

    Any agent repository can compose this client without duplicating connection
    headers, timeout handling, or retry logic.
    """

    def __init__(
        self,
        *,
        supabase_url: str,
        supabase_key: str,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not supabase_url or not supabase_key:
            raise ConfigurationError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required.")
        self._rest_base = f"{supabase_url.rstrip('/')}/rest/v1"
        self._headers = {
            "apikey": supabase_key,
            "Authorization": f"Bearer {supabase_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._external_client = http_client

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
    ) -> Any:
        headers = dict(self._headers)
        if prefer:
            headers["Prefer"] = prefer

        url = f"{self._rest_base}/{path.lstrip('/')}"
        last_exc: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                if self._external_client is not None:
                    resp = await self._external_client.request(
                        method,
                        url,
                        params=params,
                        json=json_body,
                        headers=headers,
                        timeout=self._timeout,
                    )
                else:
                    async with httpx.AsyncClient(timeout=self._timeout) as client:
                        resp = await client.request(
                            method,
                            url,
                            params=params,
                            json=json_body,
                            headers=headers,
                        )

                if resp.status_code >= 500 and attempt < self._max_retries:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue

                if resp.status_code >= 400:
                    raise RepositoryError(
                        f"Supabase request failed ({method} {path}): HTTP {resp.status_code}",
                        details={"status_code": resp.status_code, "body": resp.text[:500]},
                    )
                if not resp.text or resp.status_code == 204:
                    return None
                return resp.json()
            except RepositoryError:
                raise
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
        raise RepositoryError(
            f"Supabase network error ({method} {path}): {last_exc}"
        ) from last_exc

    async def select(
        self,
        table: str,
        params: dict[str, Any],
        *,
        optional: bool = False,
    ) -> list[dict[str, Any]]:
        try:
            data = await self.request("GET", table, params=params)
            return data if isinstance(data, list) else []
        except RepositoryError as exc:
            if optional:
                logger.warning("Optional Supabase table '%s' skipped: %s", table, exc.message)
                return []
            raise

    async def insert(
        self,
        table: str,
        payload: Any,
        *,
        ignore_duplicates: bool = False,
        return_representation: bool = False,
    ) -> Any:
        prefer_parts: list[str] = []
        if ignore_duplicates:
            prefer_parts.append("resolution=ignore-duplicates")
        prefer_parts.append("return=representation" if return_representation else "return=minimal")
        return await self.request(
            "POST",
            table,
            json_body=payload,
            prefer=",".join(prefer_parts),
        )

    async def patch(
        self,
        table: str,
        *,
        params: dict[str, Any],
        payload: dict[str, Any],
        return_representation: bool = True,
    ) -> Any:
        return await self.request(
            "PATCH",
            table,
            params=params,
            json_body=payload,
            prefer="return=representation" if return_representation else "return=minimal",
        )

    async def upload_storage_object(
        self,
        *,
        bucket: str,
        object_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        upsert: bool = True,
    ) -> dict[str, Any]:
        """Upload raw bytes to a Supabase Storage bucket using the service role key."""
        base_url = self._rest_base.removesuffix("/rest/v1")
        url = f"{base_url}/storage/v1/object/{bucket}/{object_path.lstrip('/')}"
        headers = {
            "apikey": self._headers["apikey"],
            "Authorization": self._headers["Authorization"],
            "Content-Type": content_type,
            "x-upsert": "true" if upsert else "false",
        }
        try:
            if self._external_client is not None:
                resp = await self._external_client.post(
                    url, content=data, headers=headers, timeout=self._timeout
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(url, content=data, headers=headers)
            if resp.status_code >= 400:
                raise RepositoryError(
                    f"Supabase Storage upload failed ({bucket}/{object_path}): HTTP {resp.status_code}",
                    details={"status_code": resp.status_code, "body": resp.text[:500]},
                )
            return resp.json() if resp.text else {"Key": f"{bucket}/{object_path}"}
        except RepositoryError:
            raise
        except httpx.HTTPError as exc:
            raise RepositoryError(
                f"Supabase Storage network error ({bucket}/{object_path}): {exc}"
            ) from exc


def build_supabase_client(settings: PlatformSettings | None = None) -> SupabaseRestClient:
    """Instantiate a configured `SupabaseRestClient` from centralized PlatformSettings."""
    cfg = settings or get_platform_settings()
    return SupabaseRestClient(
        supabase_url=cfg.supabase_url,
        supabase_key=cfg.supabase_key,
        timeout_seconds=cfg.supabase_timeout_seconds,
        max_retries=cfg.supabase_max_retries,
    )
