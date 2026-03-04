"""Async QVR Pro/Elite API client with Transparent Connection Manager.

Copyright (c) 2026 Silas Mariusz.
Permission to copy/modify is granted for non-commercial use only.
"""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import aiohttp
from aiohttp import ClientTimeout

from .auth import encode_password, parse_auth_response, check_auth_error
from .const import AUTH_LOGIN_PATH, DEFAULT_PREFIX, QVR_API_VERSION
from .exceptions import ApiAuthError, ApiError


class QVRProClient:
    """
    Async API Wrapper for QNAP QVR Pro/Elite.
    Includes Transparent Connection Manager for SID refresh on expiry.
    """

    def __init__(
        self,
        host: str,
        port: int,
        *,
        user: str,
        password: str,
        use_ssl: bool = False,
        prefix: str = "qvrsurveillance",
        verify_ssl: bool = False,
        timeout: float = 10.0,
    ):
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self._use_ssl = use_ssl
        self._prefix = prefix or DEFAULT_PREFIX
        self._verify_ssl = verify_ssl
        self._timeout = ClientTimeout(total=timeout)

        self._sid: str | None = None
        self._qtoken: str | None = None
        self._session: aiohttp.ClientSession | None = None
        self._lock = asyncio.Lock()

    def _base_url(self) -> str:
        scheme = "https" if self._use_ssl else "http"
        return f"{scheme}://{self._host}:{self._port}"

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            # One shared aiohttp session avoids socket churn across poll cycles.
            self._session = aiohttp.ClientSession(
                timeout=self._timeout,
                connector=aiohttp.TCPConnector(ssl=self._verify_ssl),
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def __aenter__(self) -> "QVRProClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()

    # --- Transparent Connection Manager (SID Refresh) ---

    async def _login(self) -> None:
        """Authenticate and obtain SID + qtoken."""
        url = f"{self._base_url()}{AUTH_LOGIN_PATH}"
        params = {
            "user": self._user,
            "pwd": encode_password(self._password),
            "remme": 1,
            # service must stay < 100 to receive QTS SID for surveillance APIs.
            "service": 1,
        }
        session = await self._ensure_session()
        async with session.get(url, params=params) as resp:
            text = await resp.text()
            resp.raise_for_status()
        data = parse_auth_response(text)
        check_auth_error(data)
        if data.get("authPassed") != "1":
            raise ApiAuthError(
                f"Login failed: {data.get('errorValue', 'unknown')}",
                error_code=int(data.get("errorValue", -1)),
            )
        self._sid = data.get("authSid")
        self._qtoken = data.get("qtoken")
        if not self._sid:
            raise ApiError("No authSid in response")

    async def _silent_sid_refresh(self) -> None:
        """Refresh SID using qtoken (Transparent Connection Manager)."""
        if not self._qtoken:
            await self._login()
            return
        url = f"{self._base_url()}{AUTH_LOGIN_PATH}"
        params = {
            "user": self._user,
            "qtoken": self._qtoken,
            "remme": 1,
        }
        session = await self._ensure_session()
        async with session.get(url, params=params) as resp:
            text = await resp.text()
            resp.raise_for_status()
        data = parse_auth_response(text)
        check_auth_error(data)
        if data.get("authPassed") != "1":
            await self._login()
            return
        self._sid = data.get("authSid")
        if not self._sid:
            raise ApiError("No authSid after refresh")

    async def _get_valid_sid(self) -> str:
        """Get valid SID, refreshing if needed."""
        async with self._lock:
            if not self._sid:
                await self._login()
            assert self._sid
            return self._sid

    async def _get_json(self, path: str, params: dict | None = None, retry: bool = True) -> dict:
        """GET JSON with Transparent SID refresh on auth failure."""
        params = dict(params or {})
        # Always attach a live SID so callers never handle session rotation.
        params.setdefault("sid", await self._get_valid_sid())
        params.setdefault("ver", QVR_API_VERSION)

        url = f"{self._base_url()}/{self._prefix}{path}"
        session = await self._ensure_session()

        async with session.get(url, params=params) as resp:
            text = await resp.text()
            if resp.status == 403 and retry:
                try:
                    import json
                    j = json.loads(text)
                    err = j.get("error_code")
                    if err in (-1325400063, -1325400064):
                        await self._silent_sid_refresh()
                        return await self._get_json(path, params, retry=False)
                except Exception:
                    pass
            resp.raise_for_status()
            if not text.strip():
                return {}
            import json
            return json.loads(text)

    async def _post_json(
        self,
        path: str,
        payload: dict | None = None,
        params: dict | None = None,
    ) -> dict:
        """POST JSON with an authenticated SID."""
        query = dict(params or {})
        query.setdefault("sid", await self._get_valid_sid())
        url = f"{self._base_url()}/{self._prefix}{path}"
        session = await self._ensure_session()
        async with session.post(url, params=query, json=(payload or {})) as resp:
            text = await resp.text()
            resp.raise_for_status()
            if not text.strip():
                return {}
            import json
            return json.loads(text)

    # --- API methods ---

    async def get_cameras(self) -> list[dict]:
        """Get camera list. Returns list of channel dicts."""
        data = await self._get_json("/camera/list")
        if data.get("success") in (True, "true"):
            return data.get("data", data.get("datas", []))
        raise ApiError(data.get("error_message", "Unknown"), data.get("error_code"))

    async def get_logs(
        self,
        log_type: int = 3,
        max_result: int = 50,
        start_time: int | None = None,
        end_time: int | None = None,
        global_channel_id: str | None = None,
    ) -> dict:
        """
        Get logs. log_type: 1=System Events, 2=Connections, 3=Surveillance Events.
        """
        params = {
            "log_type": log_type,
            "max_result": max_result,
            "sort_field": "time",
            "dir": "DESC",
        }
        if start_time is not None:
            params["start_time"] = start_time
        if end_time is not None:
            params["end_time"] = end_time
        if global_channel_id:
            params["global_channel_id"] = global_channel_id
        data = await self._get_json("/logs/logs", params)
        return data

    async def get_snapshot(self, guid: str) -> bytes:
        """Get snapshot image for camera guid."""
        params = {"sid": await self._get_valid_sid(), "ver": QVR_API_VERSION}
        url = f"{self._base_url()}/{self._prefix}/camera/snapshot/{guid}"
        session = await self._ensure_session()
        async with session.get(url, params=params) as resp:
            resp.raise_for_status()
            return await resp.read()

    async def get_recording(
        self,
        guid: str,
        stream: int = 0,
        *,
        start_time: int | None = None,
        end_time: int | None = None,
        time: int | None = None,
        pre_period: int | None = None,
        post_period: int | None = None,
    ) -> bytes:
        """Get MP4 recording. Use start_time+end_time (ms) OR time+pre_period+post_period."""
        params = {"sid": await self._get_valid_sid(), "ver": QVR_API_VERSION}
        if start_time is not None and end_time is not None:
            params["start_time"] = start_time
            params["end_time"] = end_time
        elif time is not None and pre_period is not None and post_period is not None:
            params["time"] = time
            params["pre_period"] = pre_period
            params["post_period"] = post_period
        else:
            raise ValueError("Provide start_time+end_time or time+pre_period+post_period")
        url = f"{self._base_url()}/{self._prefix}/camera/recordingfile/{guid}/{stream}"
        session = await self._ensure_session()
        async with session.get(url, params=params) as resp:
            resp.raise_for_status()
            return await resp.read()

    async def get_streams(self, guid: str) -> list[dict]:
        """Get available stream definitions for a camera GUID."""
        data = await self._get_json(f"/qshare/StreamingOutput/channel/{guid}/streams", {"sid": await self._get_valid_sid()})
        streams = data.get("streams")
        if isinstance(streams, list):
            return streams
        if isinstance(data.get("streamInfos"), list):
            return data["streamInfos"]
        return []

    async def get_streaming_channels(self) -> list[dict]:
        """Get channel inventory from StreamingOutput/channels."""
        data = await self._get_json("/qshare/StreamingOutput/channels", {"sid": await self._get_valid_sid()})
        for key in ("channels", "channelInfos", "data", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        return []

    async def get_channels_with_streams(self) -> list[dict[str, Any]]:
        """Get channel list and enrich every channel with stream definitions."""
        channels = await self.get_streaming_channels()
        result: list[dict[str, Any]] = []
        for channel in channels:
            guid = channel.get("guid")
            if not isinstance(guid, str) or not guid:
                continue
            merged = dict(channel)
            try:
                merged["streams"] = await self.get_streams(guid)
            except Exception:
                merged["streams"] = []
            result.append(merged)
        return result

    async def get_live_stream_uri(
        self,
        guid: str,
        stream: int = 0,
        *,
        protocol: str = "hls",
    ) -> str:
        """Publish and return a live stream URI for the selected stream index."""
        protocol = protocol.lower()
        data = await self._post_json(
            f"/qshare/StreamingOutput/channel/{guid}/stream/{stream}/liveStream",
            payload={"protocol": protocol},
        )
        uri = data.get("resourceUris")
        if isinstance(uri, str) and uri:
            return self._normalize_live_stream_uri(uri, protocol=protocol)
        if isinstance(uri, list) and uri:
            first = uri[0]
            if isinstance(first, str):
                return self._normalize_live_stream_uri(first, protocol=protocol)
            if isinstance(first, dict):
                for key in ("uri", "url", "resourceUri"):
                    value = first.get(key)
                    if isinstance(value, str) and value:
                        return self._normalize_live_stream_uri(value, protocol=protocol)
        raise ApiError("No live stream URI in response")

    def _normalize_live_stream_uri(self, uri: str, *, protocol: str) -> str:
        """Normalize published URI for downstream HA usage."""
        if protocol != "rtsp":
            return uri
        parts = urlsplit(uri)
        if parts.scheme.lower() != "rtsp":
            return uri
        if "@" in parts.netloc:
            return uri
        # Embed auth in RTSP URI so HA/ffmpeg can open protected camera endpoints.
        user_enc = quote(self._user, safe="")
        pwd_enc = quote(self._password, safe="")
        auth_netloc = f"{user_enc}:{pwd_enc}@{parts.netloc}"
        return urlunsplit((parts.scheme, auth_netloc, parts.path, parts.query, parts.fragment))

    async def get_metadata_events(
        self,
        start_time: int,
        end_time: int,
        *,
        max_result: int = 100,
        global_channel_id: str | None = None,
    ) -> dict:
        """Query AI/object events from Metadata Vault (if supported by firmware)."""
        payload: dict[str, Any] = {
            "metadata": {
                "start_time_stamp": str(start_time),
                "end_time_stamp": str(end_time),
            }
        }
        if global_channel_id:
            payload["metadata"]["channel_guid_list"] = [global_channel_id]

        params = {
            "sid": await self._get_valid_sid(),
            "ver": QVR_API_VERSION,
            "start": 0,
            "limit": max_result,
        }
        url = f"{self._base_url()}/{self._prefix}/qvrip/Metadata/Query"
        session = await self._ensure_session()
        async with session.post(url, params=params, json=payload) as resp:
            # Metadata endpoint is optional on some QVR builds; caller handles errors.
            text = await resp.text()
            resp.raise_for_status()
            if not text.strip():
                return {}
            import json
            return json.loads(text)
