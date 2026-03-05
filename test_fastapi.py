from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()

@app.post("/hello")
def hello():
    return {}

client = TestClient(app)
print("GET /hello :", client.get("/hello").json())
print("POST /hello :", client.post("/hello").json())
print("GET /wrong :", client.get("/wrong").json())
