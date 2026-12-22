from typing import TypedDict,Annotated
import json, re
from typing import Annotated, Optional, TypedDict  
from app.audit import AuditLog

from langchain_core.messages import AnyMessage,HumanMessage,SystemMessage
from langgraph.graph import END,START,StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt   
from pydantic import BaseModel, ValidationError 


import re
from app.llm import get_llm
from app.tools import READ_ONLY_TOOLS,restart_service

ALLOWED_ACTIONS = {
    "restart_service"
}

SYSTEM_PROMPT = (
    "You are an operations engineer. Use the read-only tools to investigate the alert. "
    "Then reply only with JSON: {\"action\": \"restart_service\", \"service\": \"<name>\", \"reason\": \"<why>\"}"
)

class Proposal(BaseModel):
    action:str
    service:str
    reason:str

def extract_server(alert: str) -> str:
    """Find a server name like APP01 in the alert text."""
    match = re.search(r"\b([A-Za-z]+\d+)\b", alert)
    return match.group(1) if match else "UNKNOWN"

class AgentState(TypedDict,total=False):

    run_id : str
    alert : str
    server : str
    messages : Annotated[list[AnyMessage],add_messages]
    proposal :Optional[dict] 
    decision : Optional[dict] #Human decision
    result : Optional[dict]
    status:str #State of graph run
    error : Optional[dict] #Why run failed


#Defining steps in our graph
def build_graph(checkpointer,audit:AuditLog):
    tool_node = ToolNode(READ_ONLY_TOOLS)

    def parse_alert(state:AgentState):
        server = (state.get("server") or extract_server(state["alert"])).upper()
        audit.write(state["run_id"], "alert_received", {"alert": state["alert"], "server": server})
        return {
            "server" : server,
            "messages" : [SystemMessage(SYSTEM_PROMPT), HumanMessage(f"Alert:{state['alert']} (server : {server})")]
        }


    def investigate(state:AgentState):
        llm = get_llm(state["server"]).bind_tools(READ_ONLY_TOOLS)
        response = llm.invoke(state["messages"])
        for call in response.tool_calls:
            audit.write(state["run_id"], "tool_requested",{"tool":call["name"],"args":call["args"]})
        return {"messages" : [response]}
    
    def run_tools(state:AgentState):
        output = tool_node.invoke(state)
        for msg in output["messages"]:
            audit.write(state["run_id"],"tool_result",{"tool":msg.name,"result" : msg.content})
        return output

    def after_investigate(state:AgentState):
        return "tools" if state["messages"][-1].tool_calls else "propose"

    def propose(state:AgentState):
        try:
            if state["server"] == "UNKNOWN":
                raise ValueError("no server could be identified from the alert")
            proposal = Proposal(**json.loads(state["messages"][-1].content))
            if proposal.action not in ALLOWED_ACTIONS:
                raise ValueError(f"The action {proposal.action} not allowed")    
        except (json.JSONDecodeError, ValidationError, ValueError,TypeError) as exception:
            audit.write(state["run_id"], "proposal_invalid", {"error": str(exception)})
            return {"status" : "failed" , "proposal" : None ,"error" : str(exception)}
        audit.write(state["run_id"], "action_proposed", proposal.model_dump())
        return {"proposal" : proposal.model_dump(), "status" : "awaiting_approval"}
    
    def after_propose(state:AgentState):
        return "human_approval" if state.get("proposal") else END

    def human_approval(state:AgentState):
        decision = interrupt({"run_id":state["run_id"], "server": state["server"], "proposal" : state["proposal"]})
        audit.write(
            state["run_id"],
            "approved" if decision["approved"] else "rejected",
            {"comment": decision.get("comment")},
            actor=decision["approver"],
        )
        return {"decision" : decision}

    def after_approval(state:AgentState):
        return "execute" if state["decision"]["approved"] else "close"

    def execute(state:AgentState):
        result = restart_service(state["server"], state["proposal"]["service"])
        audit.write(state["run_id"], "action_executed", result)
        return {"result":result, "status": "completed"}

    def close(state:AgentState):
        audit.write(state["run_id"], "run_closed", {"reason": "rejected by approver"})
        return {"status" : "rejected"}

    #Building the graph and flow
    builder = StateGraph(AgentState)
    builder.add_node("parse_alert",parse_alert)
    builder.add_node("investigate",investigate)
    builder.add_node("tools",run_tools)
    builder.add_node("propose", propose)
    builder.add_node("human_approval", human_approval)
    builder.add_node("execute",execute)
    builder.add_node("close",close)

    builder.add_edge(START,"parse_alert")
    builder.add_edge("parse_alert","investigate")
    builder.add_conditional_edges("investigate",after_investigate,["tools","propose"])
    builder.add_edge("tools","investigate")
    builder.add_conditional_edges("propose",after_propose,["human_approval",END])
    builder.add_conditional_edges("human_approval", after_approval, ["execute", "close"])    
    builder.add_edge("execute",END)
    builder.add_edge("close",END)

    return builder.compile(checkpointer=checkpointer)
