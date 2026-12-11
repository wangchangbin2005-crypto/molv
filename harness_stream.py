"""Observe public text deltas on the Harness provider connection while it runs tools."""
import json
import secrets
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import model_stream


@contextmanager
def environment(env):
    publish = model_stream.listener.get()
    if not publish:
        yield env
        return
    token = secrets.token_urlsafe(32)
    upstream = env.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com/anthropic"

    class Relay(BaseHTTPRequestHandler):
        def do_POST(self):
            route = self.path.partition("?")[0]
            credential = self.headers.get("x-api-key") or self.headers.get("authorization", "").removeprefix("Bearer ")
            if route != "/v1/messages" or not secrets.compare_digest(credential, token):
                self.send_error(403)
                return
            size = int(self.headers.get("content-length", "0"))
            if not 0 < size <= 8000000:
                self.send_error(413)
                return
            body = json.loads(self.rfile.read(size))
            if upstream.startswith("https://api.deepseek.com/"):
                body["thinking"] = {"type":"disabled"}
                body.pop("output_config", None)
            headers = {"Content-Type":"application/json","x-api-key":env["DEEPSEEK_API_KEY"],
                       "anthropic-version":self.headers.get("anthropic-version","2023-06-01")}
            request = Request(upstream.rstrip("/") + route, data=json.dumps(body).encode(), headers=headers)
            try:
                response = urlopen(request, timeout=65)
            except HTTPError as exc:
                self.send_response(exc.code)
                self.end_headers()
                self.wfile.write(exc.read())
                return
            except OSError:
                self.send_error(502)
                return
            with response:
                self.send_response(response.status)
                self.send_header("Content-Type", response.headers.get("Content-Type","text/event-stream"))
                self.end_headers()
                answer = ""
                last = 0
                for line in response:
                    self.wfile.write(line)
                    self.wfile.flush()
                    if not line.startswith(b"data:"):
                        continue
                    try:
                        data = json.loads(line[5:])
                    except ValueError:
                        continue
                    delta = data.get("delta") or {}
                    if delta.get("type") == "text_delta":
                        answer += delta["text"]
                        if time.monotonic()-last > .13:
                            visible = model_stream.readable(answer)
                            if visible:
                                publish(dict(text=visible))
                            last = time.monotonic()
                    elif data.get("type") == "content_block_start" and data.get("content_block",{}).get("type")=="tool_use":
                        publish(dict(text="正在读取任务授权的合同资料…"))
                if answer and model_stream.readable(answer):
                    publish(dict(text=model_stream.readable(answer)))

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Relay) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval":.1}, daemon=True)
        thread.start()
        try:
            yield dict(env, DEEPSEEK_API_KEY=token, DEEPSEEK_BASE_URL=f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
            thread.join()
