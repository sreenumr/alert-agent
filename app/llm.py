import json,uuid

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.config import settings

class MockLLM(BaseChatModel):

    server:str = "SERVER1"

    @property
    def _llm_type(self):
        return "mock"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop = None, run_manager = None, **kwargs):
        done = {m.name: m for m in messages if isinstance(m,ToolMessage)}

        if "get_metrics" not in done:
            msg = self._call("get_metrics")

        elif "list_top_procs" not in done:
            msg = self._call("list_top_procs")

        else:
            processes = json.loads(done["list_top_procs"].content)
            top = max(processes, key=lambda p : p["cpu_usage"])
            proposal = {
                "action" : "restart_service",
                "service" : top["name"],
                "reason" : f"{top['name']} is using {top['cpu_usage']}% CPU on {self.server}"
            }
            msg = AIMessage(content=json.dumps(proposal))
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def _call(self,tool_name:str) -> AIMessage:
        return AIMessage(
            content="",
            tool_calls=[{"name": tool_name, "args": {"server": self.server}, "id": str(uuid.uuid4())}],
        )

def get_llm(server:str):
    if settings.llm_provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(model=settings.ollama_model, base_url=settings.ollama_base_url, temperature=0)
    return MockLLM(server=server)