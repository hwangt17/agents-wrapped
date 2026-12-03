"""ChatGPT data export reader.

Input: the export zip or its unzipped folder. Reads ``conversations.json``:
a list of conversations, each with ``title``, ``create_time`` and a
``mapping`` of nodes whose ``message`` has ``author.role``, ``create_time``,
``content.parts`` and ``metadata.model_slug``. The file is streamed one
conversation at a time.
"""

from . import common
from .common import parse_ts

SOURCE_KEY = "chatgpt_export"
TOOL = "ChatGPT"


def _parts_text(content):
    if not isinstance(content, dict):
        return "", 0
    parts = content.get("parts")
    texts = []
    attachments = 0
    if isinstance(parts, list):
        for p in parts:
            if isinstance(p, str):
                texts.append(p)
            elif isinstance(p, dict):
                if isinstance(p.get("text"), str):
                    texts.append(p["text"])
                else:
                    attachments += 1
    elif isinstance(content.get("text"), str):
        texts.append(content["text"])
    return "\n".join(t for t in texts if t).strip(), attachments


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
            mapping = conv.get("mapping")
            if not isinstance(mapping, dict):
                continue
            cid = "chatgpt:%s" % (conv.get("id") or conv.get("conversation_id") or convs)
            conv_ts = parse_ts(conv.get("create_time"))
            msgs = []
            for node in mapping.values():
                msg = node.get("message") if isinstance(node, dict) else None
                if not isinstance(msg, dict):
                    continue
                role = (msg.get("author") or {}).get("role")
                ts = parse_ts(msg.get("create_time")) or conv_ts
                if ts is None:
                    continue
                meta = msg.get("metadata") or {}
                if meta.get("is_visually_hidden_from_conversation"):
                    continue
                content = msg.get("content") or {}
                ctype = content.get("content_type") if isinstance(content, dict) else None
                text, att = _parts_text(content)
                msgs.append((ts, role, text, att, meta.get("model_slug"), ctype))
            msgs.sort(key=lambda m: m[0])
            act = common.Activity()
            n_user = 0
            last_turn = None
            for ts, role, text, att, model, ctype in msgs:
                if not (start <= ts < end):
                    continue
                act.add(ts)
                if role == "user":
                    last_turn = (ts, None)
                elif role == "assistant" and last_turn is not None:
                    last_turn = (last_turn[0], ts)
                if role == "user" and ctype in (None, "text", "multimodal_text") and (text or att):
                    n_user += 1
                    src["prompts"].append({"ts": ts, "text": text, "session": cid, "project": None,
                                           "pasted": 1 if att else 0, "images": att,
                                           "cmd": False})
                elif role == "assistant" and text:
                    src["replies"][model or "chatgpt"] += 1
                    common.count_phrases(src, text)
            act.finish()
            convs += 1
            if act.first is None or not n_user:
                continue
            title = conv.get("title") if isinstance(conv.get("title"), str) else None
            src["sessions"][cid] = {"first": act.first, "last": act.last, "active": act.active,
                                    "spans": act.spans, "prompts": n_user, "title": title,
                                    "project": None, "transcript": True, "last_turn": last_turn}
            if title:
                src["titles"].append((act.first, title))
    finally:
        close()
    src["coverage"]["conversations"] = convs
    return src
