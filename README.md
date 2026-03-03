# pyqvrpro-client

Async Python client for QNAP QVR Pro / QVR Elite / QVR Surveillance.

## Features

- **Transparent Connection Manager** — automatic SID refresh on expiry via qtoken
- Supports QVR Pro (`qvrpro`), QVR Elite (`qvrelite`), QVR Surveillance (`qvrsurveillance`)
- Async/await with aiohttp
- Discovery: generic API discovery endpoint probing (`/qvrentry`), UDP QNAP Finder (optional)

## Installation

```bash
pip install "pyqvrpro-client @ https://github.com/silasmariusz/pyqvrpro-client/archive/refs/tags/v0.2.0.1003.zip"
```

## Usage

```python
from pyqvrpro_client import QVRProClient

async def main():
    async with QVRProClient(
        host="192.168.1.100",
        port=8080,
        user="admin",
        password="secret",
        prefix="qvrsurveillance",
    ) as client:
        cameras = await client.get_cameras()
        logs = await client.get_logs(log_type=3, max_result=20)
```

## License

Copyright (c) 2026 Silas Mariusz.  
Copying/modification is allowed for non-commercial use only.
