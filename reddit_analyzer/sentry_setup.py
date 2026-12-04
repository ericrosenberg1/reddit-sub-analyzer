"""sentry-sdk 3 setup for Reddit Sub Analyzer.

sentry-sdk 3 removed ``send_default_pii`` for ``data_collection``, and its
defaults send more than ``send_default_pii=False`` did: the signed-in user,
request bodies, cookies, more headers, query strings, and SQL parameters.
``DATA_COLLECTION`` holds each of those off.
``reddit_analyzer/test_sentry_data_collection.py`` sends real events through
``init_sentry`` and reads the envelopes.
"""

import logging

DATA_COLLECTION = {
    "user_info": False,
    "http_bodies": [],
    "graphql": {"document": False, "variables": False},
    "gen_ai": {"inputs": False, "outputs": False},
    "mcp": {"inputs": False, "outputs": False},
    "database_query_data": False,
    "queues": False,
    "http_headers": {"request": {"mode": "off"}},
    "cookies": {"mode": "off"},
    "url_query_params": {"mode": "off"},
    "stack_frame_variables": {"mode": "denylist"},
}


def init_sentry(dsn, **overrides):
    """Start the SDK. ``overrides`` replace init keywords (the tests pass a transport)."""
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration

    kwargs = {
        "dsn": dsn,
        "integrations": [
            # 3.x names every request by its URL pattern, so transaction_style
            # is gone. Cache spans are new and on by default, and stay off.
            DjangoIntegration(cache_spans=False),
            # sentry-sdk 3 no longer enables this by itself. Without it,
            # logger.error and logger.exception make no events. `level` now
            # means Sentry Logs, which stay off, and `breadcrumb_level` is
            # the old `level`.
            LoggingIntegration(
                level=None,
                breadcrumb_level=logging.INFO,
                event_level=logging.ERROR,
            ),
        ],
        "traces_sample_rate": 0.1,
        "data_collection": DATA_COLLECTION,
    }
    kwargs.update(overrides)
    sentry_sdk.init(**kwargs)
