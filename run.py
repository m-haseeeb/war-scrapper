"""War Scrapper: uv run python run.py [--port 8770] [--no-browser]"""
import argparse
import threading
import webbrowser


def main():
    ap = argparse.ArgumentParser(prog="war-scrapper")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    import uvicorn
    from scrapper.server import app
    url = f"http://127.0.0.1:{a.port}"
    if not a.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    print(f"War Scrapper running at {url}  (Ctrl+C to stop)")
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
