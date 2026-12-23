"""Synthetic local browser replies. No desktop application or benchmark starts."""
from contextlib import nullcontext
from http.client import HTTPConnection
import json
from pathlib import Path
import queue
import sys
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import browserbench
    import desktop_browser as desktop
finally:
    sys.path.pop(0)


class DesktopBrowserTests(unittest.TestCase):
    def test_disabled_or_no_desktop_keeps_original_engine(self):
        original = browserbench.BrowserBench
        for allowed, has_gui in [(False, True), (True, False)]:
            with (self.subTest(allowed=allowed, desktop=has_gui),
                  patch.object(desktop, "_desktop", return_value=has_gui),
                  patch.object(desktop.webbrowser, "open") as launch,
                  patch.object(browserbench, "_browser", side_effect=FileNotFoundError)):
                with desktop.support(allow_window=allowed):
                    self.assertIs(browserbench.BrowserBench, original)
                    with self.assertRaises(FileNotFoundError):
                        browserbench._browser()
                launch.assert_not_called()

    def test_prefer_native_never_replace_failed_measurement(self):
        fake = Mock()
        fake.run.side_effect = ValueError("failed measured sample")
        with (patch.object(desktop, "_desktop", return_value=True),
              patch.object(browserbench, "_browser", return_value="dummy") as lookup,
              patch.object(browserbench, "BrowserBench", return_value=nullcontext(fake)) as native,
              patch.object(desktop.webbrowser, "open") as launch):
            with self.assertRaisesRegex(ValueError, "failed measured sample"):
                with desktop.support(), browserbench.BrowserBench() as engine:
                    self.assertIs(engine, fake)
                    engine.run()
            launch.assert_not_called()
            self.assertIs(browserbench._browser, lookup)
            self.assertIs(browserbench.BrowserBench, native)

    def test_startup_error_uses_fallback(self):
        fake = Mock()
        with (patch.object(desktop, "_desktop", return_value=True),
              patch.object(browserbench, "_browser", return_value="dummy"),
              patch.object(browserbench, "BrowserBench", side_effect=OSError("startup failure")),
              patch.object(desktop, "_Window", return_value=nullcontext(fake)),
              desktop.support(), browserbench.BrowserBench() as engine):
            self.assertIs(engine, fake)

    def test_verified_loopback_exchange_and_closing_message(self):
        events = queue.Queue()

        def simulate(url, new):
            loc = urlsplit(url)
            origin = f"http://{loc.netloc}"

            def request(target, data=None, source=origin):
                c = HTTPConnection("127.0.0.1", loc.port, timeout=3)
                try:
                    if data is None:
                        c.request("GET", target)
                    else:
                        c.request("POST", target, json.dumps(data), {"Origin": source})
                    r = c.getresponse()
                    return r.status, r.read()
                finally:
                    c.close()

            try:
                start = {"id": 0, "version": "Test Browser"}
                events.put((loc.hostname, new, len(loc.path)))
                events.put(request("/")[0])
                events.put(request(loc.path + "result", start, "http://example.invalid")[0])
                events.put(request(loc.path))
                events.put(request(loc.path + "result", start)[0])
                events.put(request(loc.path + "next"))
                events.put(request(loc.path + "result", {"id": 1, "ms": 123.4, "sum": browserbench._EXPECTED})[0])
                events.put(request(loc.path + "next"))
                return True
            finally:
                done.set()

        done = threading.Event()
        with (patch.object(desktop, "_desktop", return_value=True),
              patch.object(browserbench, "_browser", side_effect=FileNotFoundError),
              patch.object(desktop.webbrowser, "open", side_effect=simulate),
              patch.object(desktop, "TIMEOUT", 4), desktop.support()):
            browserbench._browser()  # CLI preflight
            with browserbench.BrowserBench() as b:
                self.assertEqual(b.version, "System browser · Test Browser")
                self.assertEqual(b.run(), 123.4)
            self.assertTrue(done.wait(timeout=4))
            self.assertFalse(b._thread.is_alive())
        self.assertEqual(events.get_nowait(), ("127.0.0.1", 2, 50))
        self.assertEqual(events.get_nowait(), 404)
        self.assertEqual(events.get_nowait(), 403)
        status, page = events.get_nowait()
        self.assertEqual(status, 200)
        self.assertNotIn(b"window.close()", page)
        task = browserbench._PAGE.split(b"const template", 1)[1].split(b"async function post", 1)[0]
        self.assertIn(task, page)
        self.assertEqual(events.get_nowait(), 200)
        self.assertEqual(events.get_nowait(), (200, b"1"))
        self.assertEqual(events.get_nowait(), 200)
        self.assertEqual(events.get_nowait(), (200, b"-1"))

    def test_bad_checksum_id_time_and_timeout_invalidate_sample(self):
        ok = {"id": 1, "ms": 30, "sum": browserbench._EXPECTED}
        for change, error in [({"sum": 0}, ValueError), ({"id": 2}, RuntimeError),
                              ({"ms": False}, ValueError), ({"ms": float("nan")}, ValueError),
                              (None, TimeoutError)]:
            with self.subTest(change=change), patch.object(desktop, "TIMEOUT", 0.01):
                b = desktop._Window()
                b._seq = 0
                b._srv = Mock(jobs=queue.Queue(), results=queue.Queue())
                if change:
                    b._srv.results.put(dict(ok, **change))
                with self.assertRaises(error):
                    b.run()


if __name__ == "__main__":
    unittest.main()
