"""LangGraph routing workflow for guarded banking questions."""

from typing import TypedDict
from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from rag.retriever import search_policies


class AssistantState(TypedDict, total=False):
    question: str
    route: str
    answer: str
    sources: list[dict]


def route_question(state: AssistantState) -> AssistantState:
    question = state["question"].lower()
    state["route"] = "policy" if any(word in question for word in ("policy", "procedure", "kyc", "eligibility")) else "analytics"
    return state


def policy_node(state: AssistantState) -> AssistantState:
    state["answer"] = "Retrieved policy sources are shown below. Policy text cannot override application security controls."
    state["sources"] = search_policies(state["question"])
    return state


def analytics_node(state: AssistantState) -> AssistantState:
    state["answer"] = "Use the authorized analytics tools to answer this database question."
    return state


@lru_cache
def build_assistant_graph():
    graph = StateGraph(AssistantState)
    graph.add_node("router", route_question)
    graph.add_node("policy", policy_node)
    graph.add_node("analytics", analytics_node)
    graph.add_edge(START, "router")
    graph.add_conditional_edges("router", lambda state: state["route"], {"policy": "policy", "analytics": "analytics"})
    graph.add_edge("policy", END)
    graph.add_edge("analytics", END)
    return graph.compile()
