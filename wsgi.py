from dotenv import load_dotenv

load_dotenv()

from app import create_app

app = create_app()

if __name__ == "__main__":  # pragma: no cover - convenience for `python wsgi.py`
    app.run(host="0.0.0.0", port=8080, debug=True)
