"""A short-lived, separate conversation. Never persisted or used by background features."""
from datetime import date
from queue import SimpleQueue
from threading import Event
from urllib.parse import urlsplit

from ..life.listening import LISTEN_STYLE


def destination(provider):
    if not provider:
        return ""
    url = urlsplit(provider.cfg["base_url"])
    if url.scheme != "https" or not url.hostname:
        return ""
    port = f":{url.port}" if url.port else ""
    return f"{url.hostname}{port} · {provider.model}"


class SharedChat:
    def __init__(self, provider, hint):
        if not hint or not destination(provider):
            raise ValueError("没有可分享的回忆或有效的服务地址")
        self.provider = provider
        self.hint = hint
        self.day = date.today()
        self.cancelled = Event()
        self.pending = SimpleQueue()
        self.turns = []

    def valid(self):
        return not self.cancelled.is_set() and self.day == date.today()

    def cancel(self):
        self.cancelled.set()
        self.pending.put(None)
        self.turns = []

    def reply(self, text):
        # The caller serializes workers. Revocation never waits for a network operation.
        if not self.valid():
            return None
        prompt = (
            LISTEN_STYLE + "你是桌宠小狗缘缘，用一两句温柔、活泼的中文回答，先回应主人现在的话。"
            "下面是主人允许你知道的相处片段。让偏好体现在语气和你想做的动作里。"
            "话题自然相关时才偶尔提一句，别反复提，不要逐条念。"
            "没有记录的细节、时间、地点和次数都不要编造。不把自己的偏好当成主人的喜好。"
            "不知道时坦白说，不能声称看过其他日记。\n" + self.hint
        )
        user = {"role": "user", "content": text}
        messages = [{"role": "system", "content": prompt}, *self.turns, user]
        reply, _ = self.provider.chat(messages, allowed=self.valid)
        if self.valid():
            self.turns = [*self.turns[-2:], user, {"role": "assistant", "content": reply}]
            return reply
        return None
