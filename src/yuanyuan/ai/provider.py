"""AI 服务接入（T4.1）：OpenAI 兼容 chat/completions，标准库实现、零新增依赖。

配置来自 data/config.json（gitignore，绝不进仓库）：
{"ai": {"base_url": …, "api_key": …, "model": …, "max_tokens": …, "monthly_token_budget": …}}

安全边界：base_url 只允许 HTTPS，且解析后的 IP 不得为环回/私网/链路本地/保留地址
（企业内网需进程显式指定 HTTPS 主机，仅 RFC1918）；禁用重定向；每次请求前重新校验（缓解 DNS rebinding）。
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from yuanyuan.profile import EDITION
from . import sse

DEFAULT_CONFIG = {
    "base_url": "https://api.openai.com/v1",
    "api_key": "",
    "model": "gpt-4o-mini",
    "max_tokens": 1000,
    "monthly_token_budget": 2_000_000,
    "timeout_s": 60,
}


class AIError(Exception):
    """AI 调用失败，消息直接展示给用户。"""


_RFC1918 = tuple(ipaddress.ip_network(cidr) for cidr in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
))


def _validate_url(url: str, config: dict | None = None) -> None:
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 for c in url):
        raise AIError("AI 服务地址格式有误")
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        raise AIError("AI 服务地址或端口格式有误") from None
    if parsed.username is not None or parsed.query or parsed.fragment or port == 0:
        raise AIError("请填写不含凭据、查询参数和片段的 AI 服务地址")
    if parsed.scheme != "https":
        raise AIError("为保护密钥，AI 服务地址必须使用 HTTPS")
    host = parsed.hostname
    if not host:
        raise AIError("AI 服务地址缺少主机名")
    port = port or 443
    trusted = os.getenv(EDITION.env("AI_TRUSTED_HOST"), "")
    allow_private = (
        config is not None and config.get("environment") is True
        and config.get("api_key") == os.getenv(EDITION.env("AI_API_KEY"), "").strip()
        and bool(config.get("api_key"))
        and url == os.getenv(EDITION.env("AI_BASE_URL"), "").strip()
        and parsed.scheme == "https" and port == 443
        and host == trusted and parsed.netloc in (host, host + ":443")
        and host != "localhost" and not host.endswith(".localhost")
        and re.fullmatch(r"(?:[a-z0-9-]+[.])+[a-z][a-z0-9-]*", host)
    )
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise AIError("AI 服务域名解析失败") from None
    if not infos:
        raise AIError("AI 服务域名解析失败")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if allow_private and any(ip in net for net in _RFC1918):
            continue
        if not ip.is_global or ip.is_reserved or ip.is_multicast:
            raise AIError(f"AI 服务地址指向内网/保留地址（{ip}），已拒绝")


def load_ai_config(path: str | Path) -> dict | None:
    """读取并合并配置；缺失/无 Key 时返回 None（AI 功能优雅降级）。"""
    # Never pair a process credential with a saved (possibly untrusted) endpoint.
    if EDITION.env("AI_API_KEY") in os.environ:
        key = os.getenv(EDITION.env("AI_API_KEY"), "").strip()
        if not key:
            return None
        url = os.getenv(EDITION.env("AI_BASE_URL"), "").strip()
        if not url.startswith("https://"):
            raise AIError(f"使用环境密钥时请指定 HTTPS 服务地址 {EDITION.env('AI_BASE_URL')}")
        return _checked_config({
            "api_key": key, "base_url": url,
            "model": os.getenv(EDITION.env("AI_MODEL"), "deepseek-v4.1-flash"),
            "environment": True,
        })
    path = Path(path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    cfg = data.get("ai") if isinstance(data, dict) else None
    if not isinstance(cfg, dict) or not cfg.get("api_key"):
        return None
    cfg.pop("environment", None)
    cfg.pop("keychain", None)
    return _checked_config(cfg)


def _checked_config(cfg: dict) -> dict:
    merged = {**DEFAULT_CONFIG, **cfg}
    for field in ("api_key", "model"):
        value = merged[field]
        if not isinstance(value, str) or not value.strip() or not value.isprintable():
            raise AIError("AI 密钥或模型名称格式有误")
        merged[field] = value.strip()
    if not merged["api_key"].isascii():
        raise AIError("AI 密钥格式有误")
    for field in ("max_tokens", "monthly_token_budget", "timeout_s"):
        try:
            merged[field] = int(merged[field])
            if not 1 <= merged[field] <= 2**31 - 1:
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            raise AIError("AI 额度、回复长度和超时必须是正整数") from None
    _validate_destination(merged)
    return merged


def _validate_destination(cfg):
    if not cfg.get("keychain"):
        _validate_url(cfg["base_url"], cfg)
        return
    if EDITION.dual:
        from .work_service import WORK_URL
        if WORK_URL and cfg["base_url"] == WORK_URL:
            return
    raise AIError("工作服务地址不匹配")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # 禁用重定向


def _stream_rejected(error):
    """Retry only a parameter rejection before any response has been accepted."""
    if error.code not in (400, 422):
        return False
    try:
        payload = json.loads(error.read(8192))
        return payload["error"]["param"] in ("stream", "stream_options", "stream_options.include_usage")
    except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError):
        return False


class Provider:
    def __init__(self, cfg: dict):
        self.cfg = _checked_config(cfg)
        if self.cfg.get("keychain"):
            from .work_service import opener
            self._opener = opener()
        else:
            self._opener = urllib.request.build_opener(_NoRedirect)

    @property
    def single_turn(self) -> bool:
        """The local work service never authorizes history or background requests."""
        return bool(self.cfg.get("keychain"))

    @property
    def model(self) -> str:
        return str(self.cfg["model"])

    def chat(self, messages: list[dict], *, allowed=None, on_delta=None) -> tuple[str, int]:
        """回调只传新增正文，完整回复和用量以返回值为准。"""
        def check():
            if allowed is not None and not allowed():
                raise AIError("本次请求已取消")

        body = {
            "model": self.cfg["model"],
            "messages": messages,
            "max_tokens": int(self.cfg["max_tokens"]),
            "temperature": 0.9,
        }
        if on_delta is not None:
            body.update(stream=True, stream_options={"include_usage": True})
        while True:
            check()
            _validate_destination(self.cfg)
            req = urllib.request.Request(
                self.cfg["base_url"].rstrip("/") + "/chat/completions",
                data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.cfg['api_key']}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            # Consent may have expired while resolving DNS.
            check()
            try:
                try:
                    response = self._opener.open(req, timeout=int(self.cfg["timeout_s"]))
                except urllib.error.HTTPError as error:
                    # Never show gateway error bodies, which can contain credentials.
                    with error:
                        if "stream" in body and _stream_rejected(error):
                            del body["stream"], body["stream_options"]
                            continue
                    raise AIError(f"AI 服务返回错误 {error.code}") from None
                with response as resp:
                    return sse.completion(resp, on_delta, check, len(req.data))
            except sse.TooLarge:
                raise AIError("AI 回复过大，请缩短对话后重试") from None
            except sse.Interrupted:
                raise AIError("AI 回复中断，请稍后重试") from None
            except (OSError, http.client.HTTPException):
                raise AIError("连不上 AI 服务，请检查网络后重试") from None
            except (KeyError, IndexError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
                raise AIError("AI 返回格式异常") from None
