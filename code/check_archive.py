from evidence import Archive, requests

def check():
    archive = Archive()
    paths = set()
    for sample in (True, False):
        cases = requests(sample)
        assert len({r["case_id"] for r in cases}) == len(cases)
        for request in cases:
            data = archive.retrieve(request)
            assert data["brief"] and data["scopes"]
            assert all(s["case_id"] == request["case_id"] for s in data["scopes"])
            ads = {a["ad_id"] for a in data["ads"]}
            for ad in data["ads"]:
                for name in (ad["media_path"] or "").splitlines():
                    if name not in paths:
                        archive.media(name)
                        paths.add(name)
            for d in data["deliveries"]:
                assert d["ad_id"] in ads, d
                assert d["delivery_date"] <= request["as_of"]
            for table in ("outcome_reports", "secondary_reports", "video_segment_metrics", "ab_tests", "limits"):
                assert all(r["reported_on"] <= request["as_of"] for r in data[table])
        print("sample" if sample else "scored", len(cases))
    print("Media files opened", len(paths))

if __name__ == "__main__":
    check()
