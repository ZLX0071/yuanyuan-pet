"""One ordered conversation and an independent queue for optional maintenance.

Workers never touch Qt widgets. The owner invalidates a generation before switching
services or privacy modes. Only short archive commits share the memory editor lock.
"""
from dataclasses import dataclass
from queue import SimpleQueue
import sqlite3
from threading import Event, RLock, Thread
import time

from . import memory
from .notes import add_note, extract_note, looks_like_note
from .provider import AIError, Provider
from ..life.listening import LISTEN_STYLE


@dataclass(eq=False)
class Turn:
    provider: Provider
    cancelled: Event
    shared: object = None
    follow_up: object = None
    muted: bool = False

    def valid(self):
        return not self.cancelled.is_set() and (self.shared is None or self.shared.valid())


class _Client:
    """All requests, including automatic ones, pass the same consent and usage checks."""
    def __init__(self, session, turn):
        self.session, self.turn = session, turn

    def chat(self, messages, **kwargs):
        return self.session.request(self.turn, messages, **kwargs)


class Conversation:
    def __init__(self, save, pack, evolution, emit):
        self.save, self.pack, self.life = save, pack, evolution
        self.emit = emit
        self.lock = RLock()
        self.generation = Event()
        self.provider = self.cfg = None
        self.foreground = SimpleQueue()
        self.background = SimpleQueue()
        self.closed = False
        self.reserved = 0
        self.reader = self.retired = None
        self.reading = None

    def configure(self, cfg):
        self.cancel()
        self.cfg = cfg
        self.provider = None
        if cfg and cfg.get("api_key"):
            self.provider = Provider(cfg)

    def cancel(self):
        with self.lock:
            self.generation.set()
            self.generation = Event()
            # A cancelled socket may be waiting for its next byte. Allow one
            # replacement reader, never an unbounded thread per cancellation.
            if self.reading is self.foreground and not (self.retired and self.retired.is_alive()):
                self.foreground.put(None)
                self.retired = self.reader
                self.foreground = SimpleQueue()
                self.reader = self._start(self.foreground)

    def shutdown(self):
        with self.lock:
            self.closed = True
            self.generation.set()
            self.foreground.put(None)
            self.background.put(None)

    def _start(self, jobs):
        worker = Thread(target=self._worker, args=(jobs,), daemon=True)
        worker.start()
        return worker

    def _worker(self, jobs):
        while (item := jobs.get()) is not None:
            fn, turn, args = item
            try:
                with self.lock:
                    if not turn.valid():
                        continue
                    if jobs is self.foreground:
                        self.reading = jobs
                fn(turn, *args)
            except (AIError, sqlite3.Error, OSError) as exc:
                if not turn.valid():
                    continue
                if fn == self._reply:
                    message = str(exc) if isinstance(exc, AIError) else "对话未能完整保存，请检查存档。"
                    if turn.shared:
                        message += "。仍可在本地问我昨天玩了什么。"
                    self.emit(turn, "error", f"（{message}）")
                elif fn == self._note:
                    self.emit(turn, "note", "自动记事未完成，可用「记一下」在本机保存。")
            finally:
                with self.lock:
                    if self.reading is jobs:
                        self.reading = None
                # Do not retain the last prompt while waiting for the next job.
                del item, args, turn

    def _submit(self, fn, turn, *args):
        if self.reader is None:
            self.reader = self._start(self.foreground)
            self._start(self.background)
        self.foreground.put((fn, turn, args))
        return turn

    def send(self, text, disclosure=False, shared=None, follow_up=None):
        turn = Turn(self.provider, self.generation, shared, follow_up)
        return self._submit(self._reply, turn, text, disclosure)

    def proactive(self, context):
        if self.provider and not self.provider.single_turn:
            self._submit(self._greet, Turn(self.provider, self.generation), context)

    def request(self, turn, messages, **kwargs):
        provider = turn.provider
        key = time.strftime("ai_usage_%Y%m")
        with self.lock:
            if not turn.valid() or provider is not self.provider or self.closed:
                raise AIError("本次对话已结束")
            used = self.save.get(key, 0)
            if type(used) is not int or used < 0:
                raise AIError("本月用量记录异常，请检查存档")
            budget = int(provider.cfg["monthly_token_budget"])
            if used + self.reserved >= budget:
                raise AIError("本月可用额度不足，稍后再试或检查额度设置")
            reserve = min(int(provider.cfg["max_tokens"]), budget - used - self.reserved)
            self.reserved += reserve
        tokens = 0
        try:
            reply, tokens = provider.chat(messages, allowed=turn.valid, **kwargs)
            return reply, tokens
        finally:
            with self.lock:
                self.reserved -= reserve
                if tokens and not self.closed:
                    self.save.set(key, int(self.save.get(key, 0) or 0) + tokens)

    def _system(self, include_memory=False):
        persona = (self.pack.personality or {}).get("prompt", "你是一只可爱的桌宠小狗。")
        life = self.life
        return (f"{persona}\n当前状态：{life.stage}，饱食 {life.hunger:.0f}，"
                f"心情 {life.mood:.0f}，亲密度 {life.intimacy:.0f}，"
                f"你们已经陪伴 {life.day_count()} 天，连续陪伴 {life.streak} 天。"
                "用一两句话回复，像狗狗一样说话，可以偶尔提到当前状态。"
                + LISTEN_STYLE + (memory.inject_block(self.save) if include_memory else ""))

    def _greet(self, turn, context):
        prompt = self._system() + f"\n现在{context}。主动说一句话（15 字内），不要提问。"
        reply, _ = self.request(turn, [{"role": "system", "content": prompt}])
        self.emit(turn, "proactive", reply)

    def _reply(self, turn, text, disclosure):
        client = _Client(self, turn)
        pieces = []
        last = -float("inf")

        def delta(piece):
            nonlocal last
            if not turn.valid() or turn.muted:
                return
            pieces.append(piece)
            now = time.monotonic()
            if now - last >= .03:
                self.emit(turn, "delta", "".join(pieces))
                pieces.clear()
                last = now

        if turn.shared:
            reply = turn.shared.reply(text, client, delta)
            if reply and turn.valid():
                self.emit(turn, "done", reply)
            return
        single = turn.provider.single_turn
        with self.lock:
            if not turn.valid():
                return
            messages = [{"role": "system", "content": self._system(not single)}]
            if not single:
                messages.extend(memory.history_rows(self.save)[-6:])
        user = {"role": "user", "content": text}
        reply, _ = client.chat([*messages, user], on_delta=delta)
        with self.lock:
            if not turn.valid():
                return
            if not single:
                history = memory.history_rows(self.save)
                history.extend((user, {"role": "assistant", "content": reply}))
                self.save.set("chat_history", history[-40:])
            self.emit(turn, "done", reply)
            if single or turn.muted:
                return
            if not disclosure and looks_like_note(text):
                self.background.put((self._note, turn, (text,)))
            if len(history) >= memory.HISTORY_THRESHOLD:
                self.background.put((self._summarize, turn, ()))

    def _note(self, turn, text):
        note = extract_note(_Client(self, turn), text)
        with self.lock:
            if note and turn.valid():
                add_note(self.save, note)
                due = f"，{note['due']} 提醒你" if note.get("due") else ""
                self.emit(turn, "note", f"记下啦：{note['text']}{due}")

    def _summarize(self, turn):
        memory.maintain(self.save, _Client(self, turn), lock=self.lock, allowed=turn.valid)
