import uuid,uvicorn
from fastapi import FastAPI,HTTPException
from langgraph.types import Command
from pydantic import BaseModel,Field
import os,sqlite3
from typing import Optional
from app.config import settings

from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_core.messages import ToolMessage
from app.graph import build_graph
from app.audit import AuditLog

class Alert(BaseModel):
    alert:str = Field(min_length=1, examples=["CPU usage high on server s1"])
    server:str | None = Field(default=None, examples = ["SERVER1"])

class Decision(BaseModel):
    approved : bool
    approver : str = Field(min_length=1, examples = ["Sreenu"])
    comment : Optional[str] = None

def create_app(data_dir: Optional[str] = None) -> FastAPI:
    data_dir = data_dir or settings.data_dir
    os.makedirs(data_dir, exist_ok=True)

    connection = sqlite3.connect(os.path.join(data_dir,"checkpoints.db"),check_same_thread=False)
    checkpointer = SqliteSaver(connection)
    audit = AuditLog(os.path.join(data_dir, "audit.db"))
    graph = build_graph(checkpointer,audit)

    app = FastAPI()

    def config_for(run_id:str) -> dict:
        return {"configurable" : {"thread_id" : run_id}}

    def summary(run_id:str) -> dict:
        state = graph.get_state(config_for(run_id))
        values = state.values
        return {
            "run_id" : run_id,
            "status" : "awaiting_approval" if state.next else values.get("status"),
            "server" : values.get("server"),
            "proposal" : values.get("proposal"),
            "error" : values.get("error"),
            "result" : values.get("result")
        }

    def require_run(run_id:str):
        state = graph.get_state(config_for(run_id))
        if not state.values:
            raise HTTPException(status_code=404, detail = "Run not found")
        return state

    @app.post("/alerts")
    def create_alert(body:Alert):
        run_id = str(uuid.uuid4())

        #Run the workflow
        graph.invoke({"run_id" : run_id, "alert" : body.alert , "server" : body.server},config_for(run_id))
        return summary(run_id)

    @app.post("/runs/{run_id}/decision")
    def decide(run_id:str, body:Decision):
        state = require_run(run_id)
        if not state.next:
            raise HTTPException(status_code=409, detail="Run is not awaiting approval")
        graph.invoke(Command(resume=body.model_dump()), config_for(run_id))
        return summary(run_id)

    @app.get("/runs/{run_id}")
    def get_run(run_id:str):
        require_run(run_id)
        return {**summary(run_id), "audit": audit.events(run_id)}

    @app.get("/health")
    def health():
        return {
            "status" : "ok"
        }

    return app
if __name__ == "__main__":
    uvicorn.run("main:app",factory=True,host="localhost",port=8000,reload=True)