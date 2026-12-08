"""The ask graph: answers a question from the archive by SQL or by graded search.

    START ► route ──sql──► sql ──(answered)──► END
              │             └──(no working query)──┐
              └──rag──► plan ◄─────────────────────┘
                         ▼
                      retrieve ► grade ──(no match yet, retry left)──► plan
                                   └──► answer ► END

`GET /api/ask/graph` returns it as Mermaid.
"""

from langgraph.graph import END, START, StateGraph

from attic.graphs.nodes.ask_nodes import (
    answer_node,
    choose_after_grade,
    choose_after_route,
    choose_after_sql,
    grade_node,
    plan_node,
    retrieve_node,
    route_node,
    sql_node,
)
from attic.graphs.states.ask_state import AskContext, AskState

graph_builder = StateGraph(AskState, context_schema=AskContext)

graph_builder.add_node("route", route_node)
graph_builder.add_node("sql", sql_node)
graph_builder.add_node("plan", plan_node)
graph_builder.add_node("retrieve", retrieve_node)
graph_builder.add_node("grade", grade_node)
graph_builder.add_node("answer", answer_node)

graph_builder.add_edge(START, "route")
graph_builder.add_conditional_edges("route", choose_after_route, ["sql", "plan"])
graph_builder.add_conditional_edges("sql", choose_after_sql, [END, "plan"])
graph_builder.add_edge("plan", "retrieve")
graph_builder.add_edge("retrieve", "grade")
graph_builder.add_conditional_edges("grade", choose_after_grade, ["plan", "answer"])
graph_builder.add_edge("answer", END)

ask_graph = graph_builder.compile()
"""The compiled graph: `ask_graph.invoke(AskState(question=...), context=AskContext(conn, paths))`."""
