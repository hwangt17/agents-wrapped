"""Claude.ai data export reader.

Input: the export zip or its unzipped folder. Reads ``conversations.json``:
a list of conversations with ``uuid``, ``name``, ``created_at`` and
``chat_messages`` (``sender``, ``text``, ``content``, ``created_at``,
``attachments``, ``files``). The export has no model names, so it adds
nothing to the model shares. The file is streamed one conversation at a time.
"""

from . import common
from .common import parse_ts

SOURCE_KEY = "claude_export"
TOOL = "Claude.ai"


def _msg_text(m):
    if isinstance(m.get("text"), str) and m["text"].strip():
        return m["text"].strip()
    out = []
    content = m.get("content")
    if isinstance(content, list):
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str):
                out.append(c["text"])
    return "\n".join(out).strip()


def collect(path, start, end, home):
    fh, close = common.open_export(path)
    if fh is None:
        return None
    src = common.new_source(SOURCE_KEY, TOOL)
    convs = 0
    try:
        for conv in common.iter_json_array(fh):
            if not isinstance(conv, dict):
                continue
            msgs = conv.get("chat_messages")
            if not isinstance(msgs, list):
                continue
            cid = "claudeai:%s" % (conv.get("uuid") or convs)
            items = []
            for m in msgs:
                if not isinstance(m, dict):
                    continue
                ts = parse_ts(m.get("created_at")) or parse_ts(conv.get("created_at"))
                if ts is None:
                    continue
                att = len(m.get("attachments") or []) + len(m.get("files") or [])
                items.append((ts, m.get("sender"), _msg_text(m), att))
            items.sort(key=lambda x: x[0])
            act = common.Activity()
            n_user = 0
            last_turn = None
            for ts, sender, text, att in items:
                if not (start <= ts < end):
                    continue
                act.add(ts)
                if sender == "human":
                    last_turn = (ts, None)
                elif sender == "assistant" and last_turn is not None:
                    last_turn = (last_turn[0], ts)
                if sender == "human" and (text or att):
                    n_user += 1
                    src["prompts"].append({"ts": ts, "text": text, "session": cid, "project": None,
                                           "pasted": 1 if att else 0, "images": 0, "cmd": False})
                elif sender == "assistant" and text:
                    common.count_phrases(src, text)
            act.finish()
            convs += 1
            if act.first is None or not n_user:
                continue
            title = conv.get("name") if isinstance(conv.get("name"), str) and conv.get("name").strip() else None
            src["sessions"][cid] = {"first": act.first, "last": act.last, "active": act.active,
                                    "spans": act.spans, "prompts": n_user, "title": title,
                                    "project": None, "transcript": True, "last_turn": last_turn}
            if title:
                src["titles"].append((act.first, title))
    finally:
        close()
    src["coverage"]["conversations"] = convs
    return src
