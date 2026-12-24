"""File and script APIs are privileged interfaces for local SSUI clients."""
from fastapi import HTTPException, Request

from server.agent_bridge import check_local


def check_workflow_client(request: Request):
    check_local(request)
    # Do not trust a hostname that happens to resolve to loopback.
    if request.url.hostname not in {"localhost", "127.0.0.1", "::1", "testserver", "testclient"}:
        raise HTTPException(403, "SSUI file and script APIs require a local hostname")
