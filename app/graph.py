from typing import TypedDict,Annotated
import json, re
from typing import Annotated, Optional, TypedDict  

from langchain_core.messages import AnyMessage,HumanMessage,SystemMessage
from langgraph.graph import END,START,StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt   
from pydantic import BaseModel, ValidationError 


import re
from llm import get_llm
from tools import READ_ONLY_TOOLS,restart_service

ALLOWED_ACTIONS = {
    "restart_service"
}

SYSTEM_PROMPT = (
    "You are an engineer. Use the read-only tools to investigate the alert."
    "Then reply only with JSON : {\"action\"\"restart_service\",\"service\":\"<name>\",\"reason\":\"<why>\"}"
)

class Proposal(BaseModel):
    action:str
    service:str
    reason:str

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
def build_graph(checkpointer = None):
    tool_node = ToolNode(READ_ONLY_TOOLS)

    def parse_alert(state:AgentState):
        match = re.search(r"\b([A-Za-z]+\d+)\b", state["alert"])
        server = match.group(1).upper() if match else "UNKNOWN"

        return {
            "server" : server,
            "messages" : [SystemMessage(SYSTEM_PROMPT), HumanMessage(f"Alert:{state['alert']} (server : {server})")]
        }

    def investigate(state:AgentState):
        llm = get_llm(state["server"]).bind_tools(READ_ONLY_TOOLS)
        response = llm.invoke(state["messages"])
        return {"messages" : [response]}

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
            return {"status" : "failed" , "proposal" : None ,"error" : str(exception)}
        return {"proposal" : proposal.model_dump(), "status" : "awaiting_approval"}
    
    def after_propose(state:AgentState):
        return "human_approval" if state.get("proposal") else END

    def human_approval(state:AgentState):
        decision = interrupt({"run_id":state["run_id"], "server": state["server"], "proposal" : state["proposal"]})
        return {"decision" : decision}

    def after_approval(state:AgentState):
        return "execute" if state["decision"]["approved"] else "close"

    def execute(state:AgentState):
        result = restart_service(state["server"], state["proposal"]["service"])
        return {"result":result, "status": "completed"}

    def close(state:AgentState):
        return {"status" : "rejected"}

    #Building the graph and flow
    builder = StateGraph(AgentState)
    builder.add_node("parse_alert",parse_alert)
    builder.add_node("investigate",investigate)
    builder.add_node("tools",tool_node)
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
