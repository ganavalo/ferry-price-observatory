"""Ελάχιστος πελάτης JSON-RPC για τον δημόσιο MCP server της Ferryhopper (χωρίς LLM, χωρίς κλειδί)."""
import itertools
import json

import requests

ENDPOINT = "https://mcp.ferryhopper.com/mcp"
CLIENT_NAME = "ferry-price-observatory"
CLIENT_VERSION = "1.0"
PROTOCOL = "2025-06-18"


class MCPError(RuntimeError):
    pass


def _parse(resp: requests.Response) -> dict:
    ctype = resp.headers.get("Content-Type", "")
    if "text/event-stream" in ctype:
        resp.encoding = "utf-8"
        msg, buf = None, []
        for line in resp.text.splitlines() + [""]:
            if line.startswith("data:"):
                buf.append(line[6:] if line[5:6] == " " else line[5:])
            elif line == "" and buf:  # τέλος γεγονότος SSE: οι γραμμές data ενώνονται με \n
                obj = json.loads("\n".join(buf))
                buf = []
                if "result" in obj or "error" in obj:
                    msg = obj
        if msg is None:
            raise MCPError(f"Κενή απάντηση SSE: {resp.text[:200]}")
        return msg
    return resp.json()


class FerryhopperMCP:
    def __init__(self, endpoint: str = ENDPOINT, timeout: int = 60):
        self.endpoint = endpoint
        self.timeout = timeout
        self.s = requests.Session()
        self.s.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": f"{CLIENT_NAME}/{CLIENT_VERSION}",
            "MCP-Protocol-Version": PROTOCOL,
        })
        self._ids = itertools.count(1)
        self._initialized = False

    def _post(self, method: str, params: dict | None = None, notify: bool = False) -> dict | None:
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            body["id"] = next(self._ids)
        r = self.s.post(self.endpoint, json=body, timeout=self.timeout)
        if notify:
            return None
        if r.status_code >= 400:
            raise MCPError(f"HTTP {r.status_code}: {r.text[:300]}")
        sid = r.headers.get("Mcp-Session-Id")
        if sid:
            self.s.headers["Mcp-Session-Id"] = sid
        msg = _parse(r)
        if "error" in msg:
            raise MCPError(str(msg["error"]))
        return msg["result"]

    def initialize(self):
        if self._initialized:
            return
        self._post("initialize", {
            "protocolVersion": PROTOCOL,
            "capabilities": {},
            "clientInfo": {"name": CLIENT_NAME, "version": CLIENT_VERSION},
        })
        self._post("notifications/initialized", notify=True)
        self._initialized = True

    def call(self, tool: str, arguments: dict) -> dict:
        self.initialize()
        res = self._post("tools/call", {"name": tool, "arguments": arguments})
        if res.get("isError"):
            text = " ".join(c.get("text", "") for c in res.get("content", []))
            raise MCPError(text or "tool error")
        if res.get("structuredContent") is not None:
            return res["structuredContent"]
        for c in res.get("content", []):
            if c.get("type") == "text":
                try:
                    return json.loads(c["text"])
                except json.JSONDecodeError:
                    pass
        raise MCPError("Η απάντηση δεν περιέχει JSON")

    def get_ports(self) -> list[dict]:
        return self.call("get_ports", {}).get("ports", [])

    def search(self, frm: str, to: str, date: str) -> dict:
        return self.call("search_ferry_trips", {
            "legs": [{"departureLocation": frm, "arrivalLocation": to, "departureDate": date}]
        })
