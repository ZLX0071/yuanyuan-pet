"""Bounded Chat Completions response reader for JSON and Server-Sent Events."""
import json

LIMIT = 2 * 1024 * 1024


class TooLarge(ValueError):
    pass


class Interrupted(ValueError):
    pass


def _events(response, check):
    """Read complete SSE records, or one ordinary JSON object from a gateway."""
    remaining = LIMIT
    fields = []
    first = True
    while True:
        check()
        raw = response.readline(remaining + 1)
        check()
        remaining -= len(raw)
        if remaining < 0:
            raise TooLarge
        if not raw:
            if fields == ["[DONE]"]:
                return
            raise Interrupted
        line = raw.decode("utf-8-sig" if first else "utf-8").rstrip("\r\n")
        if first and not line.strip():
            continue
        if first and line.lstrip().startswith("{"):
            rest = response.read(remaining + 1)
            if len(rest) > remaining:
                raise TooLarge
            check()
            yield json.loads(line + "\n" + rest.decode("utf-8")), True
            return
        first = False
        if line.startswith("data:"):
            fields.append(line[5:].removeprefix(" "))
        elif not line and fields:
            data = "\n".join(fields)
            fields.clear()
            if data == "[DONE]":
                return
            if data:
                yield json.loads(data), False
        elif line and not line.startswith((":", "event:", "id:", "retry:")):
            raise ValueError


def completion(response, on_delta, check, request_size):
    """A partial answer is display-only. Commit it only after the end marker."""
    parts = []
    tokens = 0
    for packet, plain in _events(response, check):
        if "error" in packet:
            raise Interrupted
        usage = packet.get("usage")
        if usage is not None and "total_tokens" in usage:
            tokens = int(usage["total_tokens"])
            if tokens < 0:
                raise ValueError
        choices = packet["choices"]
        if not isinstance(choices, list):
            raise ValueError
        if not choices and not plain and usage is not None:
            continue
        choice = choices[0]
        if plain:
            text = choice["message"]["content"]
        else:
            # Role announcements, reasoning fields and tool metadata aren't text.
            text = choice["delta"].get("content")
            if text is None:
                continue
        if not isinstance(text, str):
            raise ValueError
        if text:
            text.encode("utf-8")  # Reject unpaired surrogates before notifying the UI.
            parts.append(text)
            if not plain and on_delta is not None:
                check()
                on_delta(text)
    check()
    reply = "".join(parts).strip()
    if not reply:
        raise ValueError
    # Without a usage event, don't treat the entire exchange as free.
    return reply, tokens or (request_size + len(reply.encode("utf-8")))
