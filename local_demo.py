"""Offline practice server. Reject outbound socket connections and DNS lookups."""
import os
import sys


def offline(event: str, args: tuple) -> None:
    if event == "socket.connect" and args[1][0] in ("127.0.0.1","::1"):
        return
    if event == "socket.getaddrinfo" and args[0] in ("127.0.0.1","::1"):
        return
    if event in {"socket.connect", "socket.sendto", "socket.getaddrinfo", "socket.gethostbyname"}:
        raise PermissionError("Offline demo")


if __name__ == "__main__":
    sys.addaudithook(offline)
    os.environ.update(SHIELD_SHADOW="1",SHIELD_MODEL="portable",DELIVERY="mock",
                      SCAN_DB="review-demo.sqlite3",URLHAUS_TEXT_URL="",GSB_KEY="",
                      DO_NOT_TRACK="1",OTEL_SDK_DISABLED="true")
    import uvicorn
    uvicorn.run("shield.api:app",host="127.0.0.1",port=8765,access_log=False,proxy_headers=False)
