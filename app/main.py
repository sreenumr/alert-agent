import uuid,uvicorn
from fastapi import FastAPI
from pydantic import BaseModel,Field

from langchain_core.messages import ToolMessage
from app.graph import build_graph


class Alert(BaseModel):
    alert:str = Field(min_length=1, examples=["CPU usage high on server s1"])
    server:str | None = Field(default=None, examples = ["SERVER1"])

app = FastAPI()
graph = build_graph()

@app.post("/alerts")
def create_alert(body:Alert):
    run_id = str(uuid.uuid4())

    #Run the workflow
    final_state = graph.invoke({"run_id" : run_id, "alert" : body.alert , "server" : body.server})
    tool_results = {m.name : m.content for m in final_state["messages"] if isinstance(m,ToolMessage)}


    return {
        "run_id" : run_id,
        "status" : "received",
        "alert"  : body.alert,
        "llm_response" : final_state["messages"][-1].content, # Final message from llm
    }

@app.get("/health")
def health():
    return {
        "status" : "ok"
    }

if __name__ == "__main__":
    uvicorn.run("main:app",host="localhost",port=8000,reload=True)