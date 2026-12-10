"""Run one LangGraph step per process. Only the buyer's separate UI can approve."""
import argparse
import asyncio
import json
import os
from typing import TypedDict

from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from services import request


def application(url, token, path, body):
    return request(url + path, body, {"Authorization": "Bearer " + token})


async def mcp_call(url, token, name, payload):
    client = MultiServerMCPClient({"purchasing": {"transport": "streamable_http", "url": url + "/mcp",
                                                  "headers": {"Authorization": "Bearer " + token}}})
    tools = {tool.name: tool for tool in await client.get_tools()}
    if set(tools) != {"checkAvailability", "submitReservation"}:
        raise AssertionError(f"Unexpected tool list: {sorted(tools)}")
    result = await tools[name].ainvoke(payload)
    if isinstance(result, str):
        return json.loads(result)
    return json.loads(next(block["text"] for block in result if block["type"] == "text"))


class Purchase(TypedDict, total=False):
    order: str
    review: dict
    approved: bool
    result: dict


def graph(checkpointer, url, token, adapter):
    def prepare(state):
        return {"review": application(url, token, "/prepare", {"order": state["order"]})}

    def buyer_review(state):
        # Approval itself requires a separately authenticated /approve request.
        return {"approved": interrupt(state["review"]) is True}

    def submit(state):
        if adapter == "mcp":
            result = asyncio.run(mcp_call(url, token, "submitReservation", state["review"]))
        else:
            result = application(url, token, "/vercel", {"tool": "submitReservation", "input": state["review"]})
        return {"result": result}

    flow = StateGraph(Purchase)
    flow.add_node("prepare", prepare)
    flow.add_node("buyer_review", buyer_review)
    flow.add_node("submit", submit)
    flow.add_edge(START, "prepare")
    flow.add_edge("prepare", "buyer_review")
    flow.add_conditional_edges("buyer_review", lambda state: "submit" if state["approved"] else END)
    flow.add_edge("submit", END)
    return flow.compile(checkpointer=checkpointer)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("step", choices=["start", "resume", "decline", "recover", "inspect"])
    args.add_argument("thread")
    args.add_argument("--order")
    args.add_argument("--adapter", choices=["vercel", "mcp"], default="vercel")
    opts = args.parse_args()
    config = {"configurable": {"thread_id": opts.thread}}
    with PostgresSaver.from_conn_string(os.environ["CASE_WORKFLOW_PG"]) as saver:
        flow = graph(saver, os.environ["CASE_URL"], os.environ["CASE_TOKEN"], opts.adapter)
        try:
            if opts.step == "start":
                if not opts.order:
                    args.error("start requires --order")
                flow.invoke({"order": opts.order}, config)
            elif opts.step in ("resume", "decline"):
                flow.invoke(Command(resume=opts.step == "resume"), config)
            elif opts.step == "recover":
                flow.invoke(None, config)
        except ConnectionError:
            # A transport disconnect gives the buyer no statement about commit.
            print(json.dumps({"delivery": "unknown", "process": os.getpid()}))
            return
        state = flow.get_state(config)
        result = {"process": os.getpid(), "next": state.next, "state": state.values}
        if state.interrupts:
            result["review"] = state.interrupts[0].value
        print(json.dumps(result))


if __name__ == "__main__":
    main()
