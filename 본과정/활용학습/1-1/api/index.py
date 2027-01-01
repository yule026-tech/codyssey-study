from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parent.parent
CSS_DIR = ROOT_DIR / "css"
JS_DIR = ROOT_DIR / "js"

app = FastAPI(title="Trip ON")


@app.get("/api/ping")
@app.get("/ping")
def ping():
    return {"status": "ok"}


@app.get("/")
def home():
    return FileResponse(ROOT_DIR / "index.html")


app.mount("/css", StaticFiles(directory=CSS_DIR), name="css")
app.mount("/js", StaticFiles(directory=JS_DIR), name="js")
