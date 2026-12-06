"""What leaves for Sentry on sentry-sdk 3, with the options sentry_setup.py ships.

sentry-sdk 3 removed ``send_default_pii`` for ``data_collection``, whose
defaults send the signed-in user, request bodies, cookies, more headers, and
query strings. It also stopped making events from ``logger.error`` unless
``LoggingIntegration`` gets ``event_level``. These tests run the real
``init_sentry`` with a transport that records envelopes (no network), push a
failing Django request through it, and read what the SDK hands the transport.
"""

import json
import logging

import sentry_sdk
from django.http import HttpResponse
from django.test import SimpleTestCase, override_settings
from django.urls import path
from django.views.decorators.csrf import csrf_exempt
from sentry_sdk.transport import Transport

from reddit_analyzer import sentry_setup

BODY_MARKER = "body-marker-7f3a"
COOKIE_MARKER = "cookie-marker-91bc"
QUERY_MARKER = "query-marker-55de"
HEADER_MARKER = "header-marker-88aa"

log = logging.getLogger("tests.sentry_data_collection")
log.setLevel(logging.INFO)


@csrf_exempt
def boom(request):
    log.info("an info line for the breadcrumb trail")
    raise RuntimeError("boom")


@csrf_exempt
def ok(request):
    return HttpResponse("ok")


urlpatterns = [path("boom/", boom), path("ok/", ok)]


class Capture(Transport):
    def __init__(self):
        super().__init__({"dsn": None})
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)

    def items(self, *types):
        return [i for e in self.envelopes for i in e.items if i.type in types]

    def payloads(self):
        out = []
        for envelope in self.envelopes:
            for item in envelope.items:
                payload = item.payload.json
                if payload is None:
                    payload = json.loads(item.payload.get_bytes())
                out.append(payload)
        return out

    def text(self):
        """Every payload except frame locals, which these tests hold in their own variables."""
        return json.dumps(_drop_vars(self.payloads()), default=str)


def _drop_vars(node):
    if isinstance(node, dict):
        return {k: _drop_vars(v) for k, v in node.items() if k != "vars"}
    if isinstance(node, list):
        return [_drop_vars(v) for v in node]
    return node


@override_settings(ROOT_URLCONF=__name__)
class SentryDataCollectionTests(SimpleTestCase):
    def setUp(self):
        self.capture = Capture()
        sentry_setup.init_sentry(
            "https://public@o0.ingest.sentry.io/0",
            transport=self.capture,
            traces_sample_rate=1.0,
        )
        self.addCleanup(self._close)

    @staticmethod
    def _close():
        sentry_sdk.get_client().close()
        sentry_sdk.get_global_scope().set_client(None)

    def _post_boom(self):
        self.client.cookies["sessionid"] = COOKIE_MARKER
        self.client.raise_request_exception = False
        response = self.client.post(
            f"/boom/?token={QUERY_MARKER}&q=hello",
            data=json.dumps({"note": BODY_MARKER}),
            content_type="application/json",
            secure=True,
            headers={"X-Custom-Header": HEADER_MARKER, "X-Forwarded-For": "203.0.113.77"},
        )
        self.assertEqual(response.status_code, 500)
        sentry_sdk.flush()

    def test_request_event_has_no_cookies_headers_query_or_body(self):
        self._post_boom()
        events = self.capture.items("event")
        self.assertTrue(events, "the failing request made no error event")
        request = events[0].payload.json["request"]
        for key in ("cookies", "headers", "data", "query_string"):
            self.assertFalse(request.get(key), f"request.{key} is {request.get(key)!r}")
        text = self.capture.text()
        for marker in (BODY_MARKER, COOKIE_MARKER, QUERY_MARKER, HEADER_MARKER, "203.0.113.77"):
            self.assertNotIn(marker, text)

    def test_frame_locals_hold_no_request_data(self):
        """Frame locals are in the wire here, unlike text(). A view's `request`
        local serialises as its repr, with the full path and query string, and
        the SDK's default denylist has no term for the name."""
        self._post_boom()
        wire = json.dumps(self.capture.payloads(), default=str)
        for marker in (QUERY_MARKER, COOKIE_MARKER, HEADER_MARKER, BODY_MARKER, "203.0.113.77"):
            self.assertNotIn(marker, wire)

    def test_no_user_identity_on_the_event(self):
        self._post_boom()
        self.assertFalse(self.capture.items("event")[0].payload.json.get("user"))

    def test_resolved_options_hold_collection_off(self):
        dc = sentry_sdk.get_client().options["data_collection"]
        self.assertIs(dc["user_info"], False)
        self.assertEqual(dc["http_bodies"], [])
        self.assertEqual(dc["cookies"]["mode"], "off")
        self.assertEqual(dc["http_headers"]["request"]["mode"], "off")
        self.assertEqual(dc["url_query_params"]["mode"], "off")

    def test_logger_error_and_exception_make_events(self):
        """3.x makes none of these unless LoggingIntegration gets event_level."""
        log.error("plain error line")
        try:
            raise ValueError("kaboom")
        except ValueError:
            log.exception("exception line")
        sentry_sdk.flush()
        wire = json.dumps(self.capture.payloads(), default=str)
        self.assertIn("plain error line", wire)
        self.assertIn("exception line", wire)

    def test_info_logs_are_breadcrumbs_not_events_or_sentry_logs(self):
        log.info("only an info line")
        log.error("then an error")
        sentry_sdk.flush()
        self.assertEqual(self.capture.items("log"), [])
        event = self.capture.items("event")[0].payload.json
        crumbs = [c.get("message") for c in event["breadcrumbs"]["values"]]
        self.assertIn("only an info line", crumbs)
