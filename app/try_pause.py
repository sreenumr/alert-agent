#Simluate an interrupt

import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from graph import build_graph

config = {"configurable" : {"thread_id" : "demo-run-1"}}

#Start run and stop at interrupt()

conn = sqlite3.connect("demo.db", check_same_thread=False)
graph = build_graph(SqliteSaver(conn))
graph.invoke({"run_id" : "demo-run-1","alert" : "High CPU on server SERVER1"},config)

state = graph.get_state(config)
print("Paused at:", state.next)
print("Proposal:" , state.values["proposal"])
print("Waiting for:", state.tasks[0].interrupts[0].value)
conn.close()

#Simulate restart. Should resume from paused state
conn = sqlite3.connect("demo.db", check_same_thread=False)
graph = build_graph(SqliteSaver(conn))
print("After restart, still paused at ",graph.get_state(config).next)

graph.invoke(Command(resume={"approved" : True, "approver" : "Sreenu"}), config)
state = graph.get_state(config)
print("Paused at:", state.next)
print("Decision:", state.values["decision"])
print("Status:", state.values["status"])
