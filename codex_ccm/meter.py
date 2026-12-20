"""Read the existing Codex Monitor aggregates. No collection or schema changes here."""

import sqlite3
import time
from contextlib import closing


def monitor(home):
    path = home / "limit-watch" / "meter.sqlite"
    if not path.is_file():
        return {}
    now = time.time()
    try:
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
        ) as db:
            db.row_factory = sqlite3.Row
            db.execute("begin")
            windows = [
                dict(r)
                for r in db.execute("""select minutes,used,reset,ts from limits
                where ts in (select max(ts) from limits group by minutes) order by minutes desc""")
            ]
            modes = [
                dict(r)
                for r in db.execute(
                    """select model,coalesce(effort,'?') effort,
                count(*) n,sum(inp) i,sum(cache) k,sum(out) o,
                case when count(cost)=count(*) then sum(cost) end cost,
                count(distinct id||':'||cast(ts/60 as integer)) minutes
                from calls where ts>=? and ts<=? and model in ('gpt-6.3-astra','gpt-6.2-sol')
                group by model,effort""",
                    (now - 604800, now),
                )
            ]
            last = db.execute("select max(ts) from calls").fetchone()[0]
            return dict(windows=windows, modes=modes, last=last)
    except sqlite3.Error:
        return {"unavailable": True}
