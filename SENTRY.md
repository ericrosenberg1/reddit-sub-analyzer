# Sentry — Reddit Sub Analyzer

Project: `rosenberg-digital/reddit-sub-analyzer` · platform `python`

## Activation

Set `REDDIT_ANALYZER_SENTRY_DSN` in the app's environment (e.g. `.env`):

```
REDDIT_ANALYZER_SENTRY_DSN=https://a30709f9f1462639a11432faa2f47759@o4507525754060800.ingest.us.sentry.io/4511429854822400
```

Django integration auto-captures unhandled exceptions and slow requests.
Sentry is a no-op if the var is unset.

sentry-sdk is pinned `>=3.0.2,<4`. 3.x has no `[django]` extra. The options live in `reddit_analyzer/sentry_setup.py`: `data_collection` holds off the user, cookies, headers, query strings, and request bodies that 3.x collects by default, and `LoggingIntegration(level=None, breadcrumb_level=INFO, event_level=ERROR)` keeps `logger.error` and `logger.exception` making events. `reddit_analyzer/test_sentry_data_collection.py` reads the captured envelopes.
