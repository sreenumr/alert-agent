from langchain_core.tools import tool

#_ marks as private dictionaries to this file
_METRICS = {
    "SERVER1" : {
        "cpu_usage" : 96,
        "memory_usage" : 71,
    }
}

_PROCESSES = {
    "SERVER1": [
        {"pid" : "2" , "name" : "docker" , "cpu_usage" : 30},
        {"pid" : "1" , "name" : "postgres", "cpu_usage" : 10 },
    ],
}

_DEFAULT_METRICS = {"cpu_usage": 20, "memory_usage": 40,}
_DEFAULT_PROCESSES = [{"pid": 100, "name": "app-service", "cpu_usage": 15}]

@tool
def get_metrics(server:str)->dict:
    """Get current CPU and memory metrics for a server. Read-only."""
    return _METRICS.get(server.upper(), _DEFAULT_METRICS)

@tool
def list_top_procs(server:str)->list:
    """List the processes using the most CPU on a server. Read-only."""
    return _PROCESSES.get(server.upper(),_DEFAULT_PROCESSES)

READ_ONLY_TOOLS = [get_metrics,list_top_procs]

#Mock call. Invisibe to LLM. Our app calls after approval
def restart_service(server:str,service:str)->dict:
    return {"server":server,"service":service, "status":"restarted"}

