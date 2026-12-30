"""CCM Mac: replay compact metadata. Authoritative text lives in Codex rollouts."""

import json
import sys
from collections import deque


def state_dir(home, tid):
    """Keep the Mac journal separate from v13 snapshots for the same thread."""
    legacy = home / "ccm"
    if sys.platform != "darwin":
        return legacy
    mac = home / "ccm-macos"
    for folder in (mac, legacy):
        if any(
            (folder / (tid + ext)).exists() for ext in (".json", ".off", ".usage.jsonl")
        ):
            return folder
    return mac


def read_index(path):
    """Expand prefix-relative rows into v13 suffix costs and original identifiers."""
    if path.parent.name != "ccm-macos":
        return json.loads(path.read_bytes())
    rows = []
    with path.open("rb") as src:
        event = None
        for line in src:
            event = json.loads(line)
            if event.get("schema") != 1 or not line.endswith(b"\n"):
                raise ValueError(
                    "Incomplete CCM index. Retry after the next model step."
                )
            keep = event["keep"]
            if not isinstance(keep, int) or not 0 <= keep <= len(rows):
                raise ValueError("Missing CCM index checkpoint")
            rows[keep:] = event["rows"]
    if not event:
        raise ValueError("Empty CCM index")
    data = {k: event[k] for k in ("version", "used", "input", "cached")}
    data.update(rows=[], shortened={}, focused={}, enginePid=event.get("enginePid"))
    for key, size, hidden, relative, kept, pos in rows:
        data["rows"].append([key, size, hidden, event["base"] - relative])
        if kept is not None:
            data["shortened"][key] = [size, kept]
            if pos is not None:
                data["focused"][key] = pos
    return data


def events(path):
    """Never infer hidden items from an incomplete line or across a broken chain."""
    previous = path.with_name(path.name.removesuffix(".usage.jsonl") + ".previous.jsonl")
    for part in (previous, path):
        if not part.is_file():
            continue
        ready = False
        with part.open("rb") as src:
            for line in src:
                try:
                    record = json.loads(line)
                    if (
                        not line.endswith(b"\n")
                        or record["schema"] != 1
                        or not isinstance(record["id"], str)
                        or not isinstance(record["put"], dict)
                        or not isinstance(record["remove"], list)
                        or not isinstance(record["reset"], bool)
                    ):
                        ready = False
                        continue
                    if record.get("reset"):
                        ready = True
                    if ready:
                        yield record
                except (ValueError, KeyError, TypeError):
                    ready = False


class Ledger:
    """Linear memory even for many thousands of growing visibility sets.

    The caller consumes responses in transcript order. Mutable shortened/focused
    maps are read during that response only. Masks use copy-on-change since
    billing compares with one previous response.
    """

    def __init__(self, path):
        self.records = []
        self.offset = {}
        self.short_ids = set()
        for e in events(path):
            if not e.get("id") or e["id"] in self.offset:
                continue
            self.offset[e["id"]] = len(self.records)
            self.records.append(e)
            self.short_ids.update(
                k for k, (_, n, _) in e.get("put", {}).items() if n is not None
            )
        self.reset()

    def __bool__(self):
        return bool(self.records)

    def reset(self):
        self.cursor = 0
        self.hidden = {}
        self.brief = {}
        self.focus = {}

    def get(self, rid):
        if rid not in self.offset:
            return None
        n = self.offset[rid]
        if n < self.cursor:
            self.reset()
        while self.cursor <= n:
            e = self.records[self.cursor]
            self.cursor += 1
            if e["reset"]:
                self.hidden, self.brief, self.focus = {}, {}, {}
            mask = self.hidden
            for key in (*e["remove"], *e["put"]):
                if key in mask:
                    if mask is self.hidden:
                        mask = mask.copy()
                    mask.pop(key)
                self.brief.pop(key, None)
                self.focus.pop(key, None)
            for key, (size, kept, pos) in e["put"].items():
                if kept is None:
                    if mask is self.hidden:
                        mask = mask.copy()
                    mask[key] = size
                else:
                    self.brief[key] = (size, kept)
                    if pos is not None:
                        self.focus[key] = pos
            self.hidden = mask
        return dict(
            self.records[n],
            hidden=self.hidden,
            shortened=self.brief,
            focused=self.focus,
        )


def recent_masks(path):
    masks = deque(maxlen=4)
    current = set()
    for event in events(path):
        if event["reset"]:
            current = set()
        elif event["remove"] or event["put"]:
            current = current.copy()
        current.difference_update(event["remove"])
        for key, (_, kept, _) in event["put"].items():
            if kept is None:
                current.add(key)
            else:
                current.discard(key)
        masks.appendleft(current)
    return list(masks)
