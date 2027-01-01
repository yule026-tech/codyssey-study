from fastapi import FastAPI

app = FastAPI()


@app.get("/")
@app.get("/ping")
@app.get("/api/ping")
def ping():
    return {"status": "ok"}
