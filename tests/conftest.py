"""Shared test helpers. Nothing here touches the internet: tests use the local
demo server on 127.0.0.1 or httpx.MockTransport, which never opens a socket."""

import httpx
import pytest

from demo_server import DemoServer
from gapcheck import crawler as crawl_mod


class FakeClock:
    """A clock that only moves when the code under test sleeps."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class MockSite:
    """A fake site for httpx.MockTransport. Records every request it gets.

    routes: {full URL: (status, headers, body)}. Anything else is a 404.
    A value can also be an exception instance, which is raised (timeouts etc.).
    """

    def __init__(self, routes, clock=None):
        self.routes = routes
        self.clock = clock
        self.requests = []   # (method, url, time)

    def handler(self, request):
        url = str(request.url)
        self.requests.append((request.method, url, self.clock() if self.clock else None))
        answer = self.routes.get(url)
        if isinstance(answer, Exception):
            raise answer
        if answer is None:
            return httpx.Response(404, text="not found")
        status, headers, body = answer
        return httpx.Response(status, headers=headers, text=body)

    @property
    def transport(self):
        return httpx.MockTransport(self.handler)

    def urls(self):
        return [u for _, u, _ in self.requests]


def html_page(body, lang="en", head=""):
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">{head}</head>'
            f"<body>{body}</body></html>")


HTML = {"content-type": "text/html; charset=utf-8"}
TEXT = {"content-type": "text/plain"}


def make_crawler(site, start_url, clock=None, **kwargs):
    clock = clock or FakeClock()
    client = httpx.Client(transport=site.transport, follow_redirects=False,
                          headers={"User-Agent": crawl_mod.user_agent()})
    return crawl_mod.Crawler(start_url, client, clock=clock, sleep=clock.sleep, **kwargs)


@pytest.fixture
def demo_server():
    server = DemoServer().start()
    yield server
    server.stop()


@pytest.fixture
def no_wait():
    """A sleep that returns at once, so demo crawls take well under a second each."""
    return lambda seconds: None


BASE = "http://127.0.0.1:8000"
ROBOTS = BASE + "/robots.txt"


def run_cli(args, site, tmp_path):
    """Run check_gaps.run() against a MockSite with a fake clock."""
    import check_gaps
    clock = FakeClock()
    return check_gaps.run(args + ["--out", str(tmp_path)], transport=site.transport,
                          clock=clock, sleep=clock.sleep)
