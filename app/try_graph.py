from graph import build_graph

graph = build_graph()
result = graph.invoke({"run_id": "test-1", "alert": "High CPU on server SERVER1"})
for msg in result["messages"]:
    print(type(msg).__name__, "|", msg.content or msg.tool_calls)