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
                def deck(major, budget, **options):
                    profile = dict(major=major, majors=[major], budget=budget, **options)
                    user = client.post("/users", json={"profile": profile}).json()
                    response = client.get("/universities", params={"user_id": user["id"]},
                                          headers={"X-Guest-Token": user["guestId"]})
                    assert response.status_code == 200 and response.headers["X-Deck-Fallback"] == "false"
                    result = response.json()
                    assert all(major in r["programSources"] and 0 < r["cost"] and (r["cost"] <= budget or options.get("needsAid") and r["id"] in (3, 20, 203)) for r in result)
                    return result

                aid = dict(homeCountry="Russia", needsAid=True)
                assert {r["id"] for r in deck("Nursing", 5000, **aid)} == {3, 203}
                assert not deck("Nursing", 5000, needsAid=False)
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
