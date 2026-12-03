"""Grok (grok.com, the Grok apps) data export reader.

Input: the export zip, its unzipped folder, or ``prod-grok-backend.json`` itself. xAI publishes no
format spec (the export is requested at accounts.x.ai/data, or Grok → Settings → Data Controls);
this follows exports people have posted:

- ``…/prod-grok-backend.json``: ``{"conversations": [{"conversation": {id, title, create_time,
  modify_time}, "responses": [{"response": {_id, sender, message, model, create_time,
  file_attachments}}]}], "media_posts": [...], ...}``.
- ``sender`` is ``human`` or ``assistant`` (older rows: ``ASSISTANT``); ``model`` is set on human
  messages too (the model they picked), so only assistant rows count for model shares.
- ``create_time`` on a response is Mongo-style ``{"$date": {"$numberLong": "<ms>"}}`` (or a plain
  ISO string / number); on the conversation it's an ISO string.
"""

from . import common
from .common import parse_ts

SOURCE_KEY = "grok_export"
TOOL = "Grok"
FILENAME = "prod-grok-backend.json"


def ts_of(v):
    """Epoch seconds from an ISO string, a number, or {"$date": {"$numberLong": ms}} / {"$date": iso}."""
    if isinstance(v, dict):
        v = v.get("$date", v.get("$numberLong"))
        if isinstance(v, dict):
            v = v.get("$numberLong")
        if isinstance(v, str) and v.isdigit():
            v = int(v)
    return parse_ts(v)


def collect(path, start, end, home):
    fh, close = common.open_export(path, FILENAME)
    if fh is None:
        return None
    src = common.new_source(SOURCE_KEY, TOOL)
    convs = 0
    try:
        for item in common.iter_json_array(fh):
            if not isinstance(item, dict) or not isinstance(item.get("responses"), list):
                continue
            conv = item.get("conversation") if isinstance(item.get("conversation"), dict) else {}
            cid = "grok:%s" % (conv.get("id") or convs)
            conv_ts = ts_of(conv.get("create_time"))
            msgs = []
            for r in item["responses"]:
                r = r.get("response") if isinstance(r, dict) and isinstance(r.get("response"), dict) else r
                if not isinstance(r, dict):
                    continue
                ts = ts_of(r.get("create_time")) or conv_ts
                if ts is None:
                    continue
                sender = str(r.get("sender") or "").lower()
                text = r.get("message").strip() if isinstance(r.get("message"), str) else ""
                att = len(r.get("file_attachments") or [])
                msgs.append((ts, 0 if sender == "human" else 1, sender, text, att, r.get("model")))
            msgs.sort(key=lambda m: (m[0], m[1]))   # a question and its answer can share a millisecond
            act = common.Activity()
            n_user = 0
            last_turn = None
            for ts, _o, sender, text, att, model in msgs:
                if not (start <= ts < end):
                    continue
                act.add(ts)
                if sender == "human":
                    last_turn = (ts, None)
                    if text or att:
                        n_user += 1
                        src["prompts"].append({"ts": ts, "text": text, "session": cid, "project": None,
                                               "pasted": 1 if att else 0, "images": att, "cmd": False})
                elif sender == "assistant" and text:
                    if last_turn is not None:
                        last_turn = (last_turn[0], ts)
                    src["replies"][model if isinstance(model, str) and model else "grok"] += 1
                    common.count_phrases(src, text)
            act.finish()
            convs += 1
            if act.first is None or not n_user:
                continue
            title = conv.get("title") if isinstance(conv.get("title"), str) and conv["title"].strip() else None
            src["sessions"][cid] = {"first": act.first, "last": act.last, "active": act.active,
                                    "spans": act.spans, "prompts": n_user, "title": title,
                                    "project": None, "transcript": True, "last_turn": last_turn}
            if title:
                src["titles"].append((act.first, title.strip()))
    finally:
        close()
    src["coverage"]["conversations"] = convs
    return src
