import uuid,uvicorn
from fastapi import FastAPI
from pydantic import BaseModel,Field

class Alert(BaseModel):
    alert:str = Field(min_length=1, examples=["CPU usage high on server s1"])


app = FastAPI()

@app.post("/alerts")
def create_alert(body:Alert):
    run_id = str(uuid.uuid4())

    return {
        "run_id" : run_id,
        "status" : "received",
        "alert"  : body.alert
    }

@app.get("/health")
def health():
    return {
        "status" : "ok"
    }

if __name__ == "__main__":
    uvicorn.run("main:app",host="localhost",port=8000,reload=True)