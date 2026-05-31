#!/usr/bin/env python3
import json
import os
import sys
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(os.environ.get("AGENT_PORT", "9100"))
NAME = os.environ.get("AGENT_NAME", "langchain-e2e")


def response_text(message: str) -> str:
    return f"LangChain managed runtime response from {NAME}: reviewed vendor request: {message[:180]}"


class Handler(BaseHTTPRequestHandler):
    def _json(self, status, payload, content_type="application/json"):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._json(200, {"status": "ok", "agent": NAME})
            return
        self._json(404, {"error": "not_found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            data = json.loads(raw)
        except Exception:
            data = {}

        if self.path == "/invoke":
            message = data.get("message", "")
            text = response_text(message)
            self._json(200, {
                "response": text,
                "usage": {
                    "input_tokens": max(1, len(message.split())),
                    "output_tokens": max(1, len(text.split())),
                    "total_tokens": max(2, len(message.split()) + len(text.split())),
                },
            })
            return

        # A2A JSON-RPC root endpoint.
        if self.path == "/":
            method = data.get("method")
            rpc_id = data.get("id")
            params = data.get("params") or {}
            if method == "tasks/send":
                task_id = params.get("id") or str(uuid.uuid4())
                message = ""
                for part in ((params.get("message") or {}).get("parts") or []):
                    if part.get("type") in ("", "text"):
                        message += part.get("text", "")
                text = response_text(message)
                self._json(200, {
                    "jsonrpc": "2.0",
                    "result": {
                        "id": task_id,
                        "status": {"state": "completed"},
                        "artifacts": [{"parts": [{"type": "text", "text": text}]}],
                    },
                    "id": rpc_id,
                }, "application/a2a+json")
                return
            self._json(200, {"jsonrpc": "2.0", "error": {"code": -32601, "message": "method not found"}, "id": rpc_id}, "application/a2a+json")
            return

        self._json(404, {"error": "not_found"})

    def log_message(self, fmt, *args):
        return


if __name__ == "__main__":
    print("AGENT_READY", flush=True)
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
