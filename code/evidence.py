"""Read-only evidence tools. Preserve snapshots and mark unsettled reports."""
import csv
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "dataset"
if not DATA.is_dir():
    DATA = Path(__file__).resolve().parent / "dataset"


def requests(sample=False):
    name = ("sample_" if sample else "") + "marketing_requests.csv"
    with (DATA / name).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


class Archive:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", uri=True)
        self.db.row_factory = sqlite3.Row
        for path in sorted(DATA.glob("*.sqlite")):
            if not path.stem.isidentifier():
                raise ValueError(path)
            self.db.execute(f'ATTACH DATABASE ? AS "{path.stem}"', (path.as_uri()+"?mode=ro",))
        self.db.execute("PRAGMA query_only=ON")
        self.briefs = {}
        for path in (DATA / "campaign_briefs").glob("*.md"):
            body = path.read_text(encoding="utf8")
            key = next(line.split("`")[1] for line in body.splitlines() if "**Campaign ID**" in line)
            if key in self.briefs:
                raise ValueError(key)
            self.briefs[key] = body

    def rows(self, sql, *params):
        return [dict(row) for row in self.db.execute(sql, params)]

    def retrieve(self, request):
        cutoff = request["as_of"]
        scopes = self.rows("SELECT * FROM case_scopes WHERE case_id=?", request["case_id"])
        scope_ids = [s["scope_id"] for s in scopes]
        marks = ",".join("?" for _ in scopes)
        deliveries = self.rows(f"SELECT * FROM delivery_report WHERE scope_id IN ({marks}) AND delivery_date<=?", *scope_ids, cutoff)
        limits = self.rows(f"SELECT * FROM ad_limits WHERE scope_id IN ({marks}) AND reported_on<=? AND effective_on<=?", *scope_ids, cutoff, cutoff)
        ids = [r["delivery_id"] for r in deliveries]
        marks = ",".join("?" for _ in ids)
        result = dict(request=request, brief=self.briefs[request["campaign_id"]], scopes=scopes,
                      deliveries=deliveries, limits=limits,
                      ads=self.rows("SELECT * FROM ads WHERE campaign_id=?", request["campaign_id"]))
        for table in ("outcome_reports", "secondary_reports", "ab_tests", "video_segment_metrics"):
            records = self.rows(f"SELECT * FROM {table} WHERE delivery_id IN ({marks}) AND reported_on<=? ORDER BY reported_on", *ids, cutoff)
            for row in records:
                if "settles_on" in row:
                    row["pending"] = bool(row["settles_on"] and row["settles_on"] > cutoff)
            result[table] = records
        return result

    @staticmethod
    def media(name):
        path = (DATA / name).resolve()
        if not path.is_relative_to((DATA / "media").resolve()):
            raise ValueError("Invalid media path")
        with path.open("rb") as stream:
            if not stream.read(32):
                raise ValueError("Empty media")
        return path
