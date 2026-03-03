"""Discovery: UDP QNAP Finder and API discovery endpoint probing.

Copyright (c) 2026 Silas Mariusz.
Permission to copy/modify is granted for non-commercial use only.
"""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import (
    API_DISCOVERY_PATH,
    QNAP_FINDER_BROADCAST,
    QNAP_FINDER_PORTS,
    QNAP_FINDER_PROBE,
)


async def probe_discovery_endpoint(
    host: str,
    port: int,
    use_ssl: bool = False,
    timeout: float = 10.0,
    verify_ssl: bool = False,
) -> dict[str, Any]:
    """
    GET API discovery endpoint (no auth required).
    Returns: https_enable, force_ssl, ports, fw_web_ui_prefix (interface_prefix), etc.
    """
    scheme = "https" if use_ssl else "http"
    url = f"{scheme}://{host}:{port}{API_DISCOVERY_PATH}"
    connector = aiohttp.TCPConnector(ssl=verify_ssl)
    try:
        async with aiohttp.ClientSession(connector=connector) as session:
            # Probe before auth so config flow can adapt SSL/ports/prefix.
            async with session.get(url, timeout=timeout) as resp:
                resp.raise_for_status()
                return await resp.json()
    except aiohttp.ClientError:
        raise
    finally:
        await connector.close()


async def discover_qnap_udp(timeout: float = 5.0) -> list[dict[str, Any]]:
    """
    UDP broadcast to discover QNAP devices (QNAP Finder protocol).
    Returns list of discovered devices with IP, hostname, etc.
    """
    devices: list[dict[str, Any]] = []
    loop = asyncio.get_event_loop()

    def _recv(sock: asyncio.DatagramTransport | None) -> None:
        pass  # Handled in protocol

    class DiscoveryProtocol(asyncio.DatagramProtocol):
        def __init__(self) -> None:
            self.transport: asyncio.DatagramTransport | None = None
            self.found: list[dict] = []

        def connection_made(self, transport: asyncio.BaseTransport) -> None:
            self.transport = transport  # type: ignore
            for port in QNAP_FINDER_PORTS:
                try:
                    self.transport.sendto(
                        QNAP_FINDER_PROBE,
                        (QNAP_FINDER_BROADCAST, port),
                    )
                except OSError:
                    pass

        def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
            # Parse response - simplified; full parser would decode QNAP binary format
            ip = addr[0]
            self.found.append({"ip": ip, "raw": data[:64].hex()})

        def error_received(self, exc: Exception) -> None:
            pass

        def connection_lost(self, exc: Exception | None) -> None:
            pass

    try:
        proto = DiscoveryProtocol()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: proto,
            local_addr=("0.0.0.0", 0),
        )
        await asyncio.sleep(timeout)
        transport.close()
        devices = proto.found
    except (OSError, asyncio.CancelledError):
        pass

    return devices


def get_interface_prefix(qvrentry_data: dict) -> str:
    """Extract API prefix from qvrentry. qvrpro, qvrelite, qvrsurveillance."""
    return qvrentry_data.get("fw_web_ui_prefix", "qvrpro") or "qvrpro"


async def probe_qvrentry(
    host: str,
    port: int,
    use_ssl: bool = False,
    timeout: float = 10.0,
    verify_ssl: bool = False,
) -> dict[str, Any]:
    """Backward-compatible alias for older callers."""
    return await probe_discovery_endpoint(
        host=host,
        port=port,
        use_ssl=use_ssl,
        timeout=timeout,
        verify_ssl=verify_ssl,
    )
