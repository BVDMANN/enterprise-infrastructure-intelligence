"""End-to-end transport security tests for the Linux EII agent."""

from __future__ import annotations

import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from collector import AgentClient, run_forever

TOKEN = "eii_agent_transport-test-never-a-real-secret"
REDIRECT_STATUSES = (301, 302, 303, 307, 308)


class AgentTransportSecurityTests(unittest.TestCase):
    def _start_server(
        self, status: int, body: bytes = b""
    ) -> tuple[ThreadingHTTPServer, threading.Thread]:
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                server = self.server
                if self.path == "/capture":
                    server.redirect_target_hit = True
                    self.send_response(200)
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"{}")
                    return

                server.request_path = self.path
                server.authorization = self.headers.get("Authorization")
                if server.response_status in REDIRECT_STATUSES:
                    self.send_response(server.response_status)
                    self.send_header("Location", server.redirect_target)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return

                response_body = server.response_body
                self.send_response(server.response_status)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(response_body)))
                self.end_headers()
                self.wfile.write(response_body)

            def do_GET(self) -> None:
                self.server.redirect_target_hit = True
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, _format: str, *_args: object) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.response_status = status
        server.response_body = body
        server.redirect_target = (
            f"http://127.0.0.1:{server.server_port}/capture"
        )
        server.redirect_target_hit = False
        server.request_path = None
        server.authorization = None

        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, thread

    @staticmethod
    def _stop_server(
        server: ThreadingHTTPServer, thread: threading.Thread
    ) -> None:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    def test_real_http_redirect_statuses_are_rejected_before_token_forwarding(
        self,
    ) -> None:
        for status in REDIRECT_STATUSES:
            with self.subTest(status=status):
                server, thread = self._start_server(status)
                try:
                    client = AgentClient(
                        f"http://127.0.0.1:{server.server_port}",
                        TOKEN,
                        timeout=2,
                    )

                    with self.assertRaisesRegex(
                        RuntimeError, f"HTTP {status}"
                    ) as raised:
                        client.heartbeat()

                    self.assertEqual(
                        server.request_path, "/api/v1/agent/heartbeat"
                    )
                    self.assertEqual(
                        server.authorization, f"Bearer {TOKEN}"
                    )
                    self.assertFalse(server.redirect_target_hit)
                    self.assertNotIn(TOKEN, str(raised.exception))
                finally:
                    self._stop_server(server, thread)

    def test_http_error_body_is_not_exposed_to_agent_logs_or_callers(self) -> None:
        body = f"internal diagnostic containing {TOKEN}".encode("utf-8")
        server, thread = self._start_server(500, body)
        try:
            client = AgentClient(
                f"http://127.0.0.1:{server.server_port}",
                TOKEN,
                timeout=2,
            )

            class StopAfterFirstWait:
                stopped = False

                def is_set(self) -> bool:
                    return self.stopped

                def wait(self, _timeout: float) -> bool:
                    self.stopped = True
                    return True

            with self.assertLogs("eii-linux-agent", level="ERROR") as captured:
                run_forever(client, interval=10, stop_event=StopAfterFirstWait())

            logged = "\n".join(captured.output)
            self.assertIn("Agent API returned HTTP 500", logged)
            self.assertNotIn(TOKEN, logged)
            self.assertNotIn("internal diagnostic", logged)
            self.assertEqual(server.authorization, f"Bearer {TOKEN}")
        finally:
            self._stop_server(server, thread)


if __name__ == "__main__":
    unittest.main()
