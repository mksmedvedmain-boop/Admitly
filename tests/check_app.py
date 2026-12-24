"""Run from the repository root in a fresh process with dependencies installed."""
import json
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
