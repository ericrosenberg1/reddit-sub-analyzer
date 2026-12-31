"""The rate limiter's idea of a visitor, and what docker-compose.yml opens to the network."""
import re
from pathlib import Path

from django.conf import settings
from django.test import RequestFactory, SimpleTestCase, override_settings

from reddit_analyzer.middleware import RateLimitMiddleware


class ClientIpTests(SimpleTestCase):
    def ip(self, forwarded=None):
        extra = {'HTTP_X_FORWARDED_FOR': forwarded} if forwarded is not None else {}
        request = RequestFactory().get('/', REMOTE_ADDR='10.0.0.2', **extra)
        return RateLimitMiddleware(lambda r: None)._get_client_ip(request)

    def test_header_is_ignored_with_no_proxy(self):
        self.assertEqual(self.ip('1.2.3.4'), '10.0.0.2')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_only_the_address_our_proxy_added_counts(self):
        self.assertEqual(self.ip('6.6.6.6, 203.0.113.9'), '203.0.113.9')
        self.assertEqual(self.ip('203.0.113.9'), '203.0.113.9')
        self.assertEqual(self.ip(), '10.0.0.2')

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_two_proxies(self):
        self.assertEqual(self.ip('6.6.6.6, 203.0.113.9, 172.18.0.1'), '203.0.113.9')
        self.assertEqual(self.ip('172.18.0.1'), '10.0.0.2')


class ComposeTests(SimpleTestCase):
    compose = (Path(settings.BASE_DIR) / 'docker-compose.yml').read_text()

    def test_only_web_publishes_a_port(self):
        self.assertEqual(self.compose.count('ports:'), 1)
        self.assertNotRegex(self.compose, r'(5432:5432|6379:6379)')

    def test_the_database_password_has_no_default(self):
        uses = re.findall(r'\$\{DB_POSTGRES_PASSWORD[^}]*\}', self.compose)
        self.assertEqual(len(uses), 4)
        self.assertTrue(all(':?' in use for use in uses), uses)
