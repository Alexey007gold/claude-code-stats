from collections import defaultdict
from datetime import datetime, timezone

from . import settings
from .attribution import WRITE_CATEGORIES
from .sessions import _day_from_ms


def _is_prompt(entry):
    return bool(entry.get("sessionId")) and bool(entry.get("timestamp")) \
        and not entry.get("display", "").startswith("/")


def group_history_by_session(history):
    grouped = defaultdict(list)
    for entry in history or []:
        if _is_prompt(entry):
            grouped[entry["sessionId"]].append(entry)
    for entries in grouped.values():
        entries.sort(key=lambda e: e["timestamp"])
    return grouped


def _session_from_entries(session_id, entries):
    timestamps = [e["timestamp"] for e in entries]
    daily = defaultdict(int)
    hour_hist = defaultdict(int)
    weekday_hist = defaultdict(int)
    for ts in timestamps:
        daily[_day_from_ms(ts)] += 1
        local = datetime.fromtimestamp(ts / 1000)
        hour_hist[local.hour] += 1
        weekday_hist[local.weekday()] += 1
    return {
        "session_id": session_id,
        "project_dir": "",
        "project_path": entries[0].get("project", ""),
        "timestamps": timestamps,
        "models": {},
        "daily_models": {},
        "daily_message_count": daily,
        "hour_hist": hour_hist,
        "weekday_hist": weekday_hist,
        "tools": {},
        "tool_tokens": {},
        "reasoning_output_tokens": 0,
        "reasoning_cost": 0.0,
        "write_categories": {cat: 0 for cat in WRITE_CATEGORIES},
        "skills": {},
        "hooks": {},
        "compactions": 0,
        "compaction_events": [],
        "message_count": len(entries),
        "user_message_count": len(entries),
        "assistant_message_count": 0,
        "tool_result_count": 0,
        "command_message_count": 0,
        "interrupt_count": 0,
        "meta_message_count": 0,
        "first_prompt": entries[0].get("display", "")[:200],
        "file_size": 0,
        "slug": "",
        "source": settings.SOURCE_LABEL,
        "agent_dispatches": [],
        "subagents": [],
        "is_subagent": False,
        "from_history": True,
    }


def history_only_sessions(history, known_session_ids):
    return {
        sid: _session_from_entries(sid, entries)
        for sid, entries in group_history_by_session(history).items()
        if sid not in known_session_ids
    }


def history_messages(entries):
    return [
        {
            "role": "user",
            "content": e.get("display", ""),
            "timestamp": datetime.fromtimestamp(e["timestamp"] / 1000, tz=timezone.utc).isoformat(),
        }
        for e in entries
    ]
