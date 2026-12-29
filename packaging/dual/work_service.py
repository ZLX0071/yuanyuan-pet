"""Opt-in local Mac transport. Neither this module nor endpoint data ships with the community app."""
import http.client
import socket
import subprocess
import urllib.request
from urllib.parse import urlparse

from .local_endpoint import WORK_URL, WORK_MODEL, WORK_ADDRESS
from .provider import AIError, DEFAULT_CONFIG, Provider, _NoRedirect


class _OfficeConnection(http.client.HTTPSConnection):
    """Connect to the configured address, retaining TLS SNI and hostname verification."""
    def __init__(self, host, **kwargs):
        if not WORK_URL or host != urlparse(WORK_URL).netloc:
            raise AIError("工作服务域名不匹配")
        super().__init__(host, **kwargs)
        self._create_connection = self._connect_direct

    def _connect_direct(self, pair, timeout, source_address):
        if pair != (self.host, 443):
            raise AIError("工作服务端口不匹配")
        return socket.create_connection((WORK_ADDRESS, 443), timeout, source_address)


class _OfficeHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_OfficeConnection, req)


def opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect, _OfficeHandler)


def work_config():
    if not WORK_URL:
        return None
    try:
        item = subprocess.run(["/usr/bin/security", "find-generic-password", "-a", "yuanyuan",
                               "-s", "io.github.zlx0071.yuanyuan-pet.llmops", "-w"],
                              capture_output=True, timeout=8)
        key = item.stdout.decode("ascii").strip()
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        raise AIError("无法读取缘缘的钥匙串项") from None
    if item.returncode or not key:
        return None
    return dict(DEFAULT_CONFIG, base_url=WORK_URL, api_key=key, model=WORK_MODEL,
                environment=True, keychain=True, timeout_s=30)


def check_service():
    try:
        cfg = work_config()
        if not cfg:
            return 2
        reply, tokens = Provider(cfg).chat([{"role": "user", "content": "你好，请只回复OK"}])
        print("AI connection OK", tokens, flush=True)
        return 0 if reply.strip() else 1
    except AIError as error:
        print(error, flush=True)
        return 1
