"""Run from the repository root in a fresh process with dependencies installed."""
import hashlib
import hmac
import json
import secrets
import time
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check():
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "test.db"
        os.environ["DATABASE_URL"] = "sqlite:///" + db.as_posix()
        os.environ["TELEGRAM_BOT_POLLING"] = "0"
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)

        # Import only after isolating the database used by startup migrations.
        import main
        from tools import make_unidata

        rows = json.loads((ROOT / "data/universities.json").read_text(encoding="utf-8"))
        assert rows and len({row["id"] for row in rows}) == len(rows)
        try:
            with TestClient(main.app) as client:
                full_need = {1, 27, 28, 29, 130, 132, 134, 145, 201, 202, 203, 204, 205, 213, 339,
                             33, 34, 128, 129, 131, 226, 336, 343, 406, 409, 412, 413}

                def deck(major, budget, **options):
                    profile = dict(major=major, majors=[major], budget=budget, **options)
                    user = client.post("/users", json={"profile": profile}).json()
                    response = client.get("/universities", params={"user_id": user["id"]},
                                          headers={"X-Guest-Token": user["guestId"]})
                    assert response.status_code == 200 and response.headers["X-Deck-Fallback"] == "false"
                    result = response.json()
                    assert all(major in r["programSources"] and 0 < r["cost"] and (r["cost"] <= budget or options.get("needsAid") and r["id"] in full_need | {3, 20}) for r in result)
                    return result

                aid = dict(homeCountry="Russia", needsAid=True)
                nursing = {r["id"]: r for r in deck("Nursing", 5000, **aid)}
                assert set(nursing) == {3, 203}
                assert nursing[203]["cost"] == 99412
                assert nursing[203]["programSources"]["Nursing"].startswith("https://catalog.upenn.edu/")
                assert nursing[3]["programSources"]["Nursing"].startswith("https://bulletin.miami.edu/")
                assert 203 not in {r["id"] for r in deck("Nursing", 99411, needsAid=False)}
                assert not deck("Nursing", 5000, needsAid=False)
                low = {r["id"]: r for r in deck("Computer Science", 5000, **aid)}
                assert full_need <= low.keys(), full_need - low.keys()
                assert all(low[i]["fundingUrl"].startswith("https://") for i in full_need)
                assert low[202]["cost"] == 97985 and low[205]["cost"] == 99994
                assert low[132]["cost"] == 97386 and low[339]["cost"] == 93338
                assert low[132]["programSources"]["Computer Science"].startswith("https://www.middlebury.edu/")
                assert low[34]["cost"] == 97309
                linguistics = {r["id"]: r for r in deck("Linguistics", 5000, **aid)}
                assert 373 not in linguistics and 34 in linguistics
                assert linguistics[34]["programSources"]["Linguistics"].startswith("https://ga.rice.edu/")
                assert 20 not in low
                assert not full_need.intersection(r["id"] for r in deck("Computer Science", 5000, needsAid=False))
                assert not deck("Computer Science", 5000, degreeLevel="master", **aid)
                assert {33, 220}.isdisjoint(r["id"] for r in deck("Nursing", 120000))
                nurses = deck("Nursing", 120000, **aid)
                assert nurses and all(r["fundingUrl"].startswith("https://") for r in nurses)
                assert not deck("Nursing", 120000, needsAid=True)
                assert not deck("Nursing", 120000, countries=["Russia"])
                assert not deck("Linguistics", 0)
                linguists = deck("Linguistics", 8000, countries=["Russia"])
                assert {r["id"] for r in linguists} == {280, 281, 371}
                assert not deck("Linguistics", 7999, countries=["Russia"])
                assert not deck("Linguistics", 120000, countries=["Russia"], degreeLevel="phd")
                assert not any(r["id"] == 373 for r in deck("Linguistics", 120000))
                # Exercise the actual sign-in route with an isolated, disposable test key.
                token = secrets.token_hex(32)
                os.environ["TELEGRAM_BOT_TOKEN"] = token
                data = {"id": 123456, "first_name": "Test", "auth_date": int(time.time())}
                message = "\n".join(f"{key}={data[key]}" for key in sorted(data))
                key = hashlib.sha256(token.encode()).digest()
                data["hash"] = hmac.new(key, message.encode(), hashlib.sha256).hexdigest()
                payload = {"provider": "telegram", "telegramData": data}
                login = client.post("/auth/social", json=payload)
                assert login.status_code == 200 and login.json()["sessionToken"]
                assert client.post("/auth/social", json=payload).status_code == 401
                os.environ.pop("TELEGRAM_BOT_TOKEN")
                health = client.get("/health")
                assert health.json() == {"status": "ok", "universities": len(rows)}
                for path in ("/", "/docs", "/auth/config", "/auth/telegram/config",
                             "/app.js", "/styles.css", "/unidata.js", "/sitemap.xml", "/robots.txt"):
                    response = client.get(path)
                    assert response.status_code == 200 and response.content, path
                    if path.endswith((".js", ".css", ".xml", ".txt")):
                        assert response.content == (ROOT / "frontend" / path[1:]).read_bytes(), path
        finally:
            main.engine.dispose()

        output = Path(tmp) / "unidata.js"
        make_unidata.OUT = str(output)
        make_unidata.main()
        assert output.read_text(encoding="utf-8") == (ROOT / "frontend/unidata.js").read_text(
            encoding="utf-8"
        ), "Regenerate frontend/unidata.js with python tools/make_unidata.py"
        print(f"API, static files and generated catalog OK ({len(rows)} universities)")


if __name__ == "__main__":
    check()
