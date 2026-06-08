# =============================================================================
# COURSE 3 — TEST 4: HUMAN APPROVAL CHECKPOINT (HUMAN-IN-THE-LOOP)
# =============================================================================
# WHAT THIS DOES:
#   An agent that reads a legal document, finds the highest-risk clause,
#   then PAUSES and waits for a human to type "approve" or "reject".
#
#   Scenario A — You type "approve":
#     The agent continues, produces a full completed report.
#
#   Scenario B — You type "reject":
#     The agent flags the clause as UNRESOLVED and generates an escalation notice.
#
# KEY CONCEPT — interrupt():
#   LangGraph's interrupt() function is how you pause a graph mid-execution
#   and hand control back to a human. The graph saves its state using the
#   MemorySaver checkpointer, waits, and then resumes exactly where it left off
#   when you call graph.invoke() again with Command(resume=...).
#
# KEY CONCEPT — MemorySaver + thread_id:
#   The checkpointer saves the full graph state between the first invoke()
#   (which pauses at interrupt) and the second invoke() (which resumes).
#   Without the checkpointer, the state would be lost when the script pauses.
#
# HOW TO RUN:
#   python test4_human_checkpoint.py
#   When prompted, type "approve" or "reject" and press Enter.
#
# ON DEMO DAY:
#   Run scenario A first (approve), then scenario B (reject).
#   The instructor will see the script pause and wait for your input each time.
# =============================================================================

import os
from typing import TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command
from langchain_openai import ChatOpenAI

load_dotenv()

llm = ChatOpenAI(model="gpt-4o", temperature=0)


# =============================================================================
# STEP 1 — DEFINE THE STATE
# =============================================================================

class ApprovalState(TypedDict):
    document_text: str      # full document text
    flagged_clause: str     # the risky clause the agent found
    flagged_reason: str     # why this clause is considered high risk
    human_decision: str     # "approve" or "reject" — filled in by human input
    final_result: str       # the agent's final output after the decision


# =============================================================================
# STEP 2 — NODE 1: ANALYSE THE DOCUMENT
# =============================================================================

def analyze_document(state: ApprovalState) -> dict:
    """
    Reads the document and identifies the single highest-risk clause.
    This runs automatically before any human involvement.
    """
    prompt = (
        "Read this legal document carefully and identify the single highest-risk clause — "
        "the one most likely to cause legal or financial harm if overlooked or accepted without review.\n\n"
        "Return your answer in EXACTLY this format — nothing else:\n"
        "CLAUSE: [the exact text of the risky clause]\n"
        "REASON: [one sentence explaining why this clause is high risk]\n\n"
        f"Document:\n{state['document_text']}"
    )

    response = llm.invoke(prompt)

    # Parse the two fields from the LLM's response
    flagged_clause = "Unknown — could not parse clause"
    flagged_reason = "Unknown — could not parse reason"

    for line in response.content.strip().split("\n"):
        if line.startswith("CLAUSE:"):
            flagged_clause = line.replace("CLAUSE:", "").strip()
        if line.startswith("REASON:"):
            flagged_reason = line.replace("REASON:", "").strip()

    print(f"\n>>> Analysis complete. High-risk clause identified.")
    return {
        "flagged_clause": flagged_clause,
        "flagged_reason": flagged_reason
    }


# =============================================================================
# STEP 3 — NODE 2: PAUSE AND WAIT FOR HUMAN INPUT
# =============================================================================
# interrupt() is the key here.
# When LangGraph hits this function, it:
#   1. Saves the full graph state to the checkpointer
#   2. Returns control to your code with an __interrupt__ event
#   3. Waits until you call graph.invoke(Command(resume=...))
#   4. Resumes from this exact point with the value you passed in Command(resume=...)
#
# The value you pass to interrupt() is what gets shown in the __interrupt__ event
# — use it to tell the human what they need to review.
# =============================================================================

def await_human_approval(state: ApprovalState) -> dict:
    """
    Pauses the graph and waits for the human to type "approve" or "reject".
    The decision comes back via Command(resume=decision) in the runner function.
    """
    # interrupt() pauses the graph and passes this data back to the caller
    decision = interrupt({
        "message": "HIGH-RISK CLAUSE FOUND — HUMAN REVIEW REQUIRED",
        "flagged_clause": state["flagged_clause"],
        "flagged_reason": state["flagged_reason"],
        "instruction": "Type 'approve' to continue processing or 'reject' to escalate"
    })

    # When the graph resumes, decision = whatever was passed to Command(resume=...)
    return {"human_decision": decision}


# =============================================================================
# STEP 4 — NODE 3A: HANDLE APPROVED
# =============================================================================

def handle_approved(state: ApprovalState) -> dict:
    """
    Runs when the human approves the flagged clause.
    Produces a complete document summary noting the clause was reviewed.
    """
    prompt = (
        "The following high-risk clause has been reviewed and approved by a qualified lawyer.\n\n"
        f"Approved clause: {state['flagged_clause']}\n"
        f"Risk noted: {state['flagged_reason']}\n\n"
        "Now produce a brief legal summary of the full document. "
        "Note that the high-risk clause was reviewed and approved. "
        "The summary should be suitable for a client-facing report.\n\n"
        f"Document:\n{state['document_text']}"
    )
    result = llm.invoke(prompt)
    return {
        "final_result": (
            f"STATUS: APPROVED — PROCESSING COMPLETE\n"
            f"{'='*50}\n"
            f"{result.content}"
        )
    }


# =============================================================================
# STEP 5 — NODE 3B: HANDLE REJECTED
# =============================================================================

def handle_rejected(state: ApprovalState) -> dict:
    """
    Runs when the human rejects the flagged clause.
    Produces an escalation notice — no further processing occurs.
    """
    return {
        "final_result": (
            f"STATUS: UNRESOLVED — ESCALATED FOR REVIEW\n"
            f"{'='*50}\n\n"
            f"The reviewing lawyer has REJECTED the following high-risk clause.\n"
            f"This document cannot proceed until the clause is renegotiated.\n\n"
            f"FLAGGED CLAUSE:\n{state['flagged_clause']}\n\n"
            f"RISK:\n{state['flagged_reason']}\n\n"
            f"ACTION REQUIRED:\n"
            f"Return the document to the sender requesting amendment of the flagged clause.\n"
            f"Do not sign or execute this document in its current form."
        )
    }


# =============================================================================
# STEP 6 — ROUTING FUNCTION (after human decision)
# =============================================================================

def route_decision(state: ApprovalState) -> str:
    """
    Reads human_decision from state and routes to the appropriate handler.
    """
    if state.get("human_decision", "").lower().strip() == "approve":
        return "handle_approved"
    return "handle_rejected"  # any response other than "approve" treats as reject


# =============================================================================
# STEP 7 — BUILD THE GRAPH
# =============================================================================

builder = StateGraph(ApprovalState)

builder.add_node("analyze_document", analyze_document)
builder.add_node("await_human_approval", await_human_approval)
builder.add_node("handle_approved", handle_approved)
builder.add_node("handle_rejected", handle_rejected)

builder.add_edge(START, "analyze_document")
builder.add_edge("analyze_document", "await_human_approval")

# After await_human_approval, route based on what the human typed
builder.add_conditional_edges(
    "await_human_approval",
    route_decision,
    {
        "handle_approved": "handle_approved",
        "handle_rejected": "handle_rejected"
    }
)

builder.add_edge("handle_approved", END)
builder.add_edge("handle_rejected", END)

# MemorySaver is REQUIRED for interrupt() to work
# It saves the graph state while waiting for the human's input
checkpointer = MemorySaver()
graph = builder.compile(checkpointer=checkpointer)


# =============================================================================
# STEP 8 — RUNNER FUNCTION
# =============================================================================

def run_with_approval(document_path: str, thread_id: str = "approval-demo"):
    """
    Runs the full approval workflow for a document.
    Pauses at the interrupt, waits for your input, then resumes.

    Args:
        document_path: path to the legal document file
        thread_id:     unique ID for this session (change it to start fresh)
    """
    with open(document_path, "r", encoding="utf-8") as f:
        text = f.read()

    # Config must include a thread_id for the checkpointer to work
    config = {"configurable": {"thread_id": thread_id}}

    # ── FIRST INVOCATION ──────────────────────────────────────────────────
    # This runs analyze_document, then hits await_human_approval which calls
    # interrupt(). The graph pauses and we get an __interrupt__ event back.
    # ─────────────────────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print("Starting document analysis...")
    print("="*60)

    for event in graph.stream(
        {"document_text": text},
        config=config,
        stream_mode="updates"
    ):
        if "__interrupt__" in event:
            # Extract the data that was passed to interrupt()
            interrupt_data = event["__interrupt__"][0].value

            # Show the human what needs reviewing
            print(f"\n{'='*60}")
            print(interrupt_data["message"])
            print("="*60)
            print(f"\nFlagged clause:\n{interrupt_data['flagged_clause']}")
            print(f"\nRisk:\n{interrupt_data['flagged_reason']}")
            print(f"\n{interrupt_data['instruction']}")
            print("="*60)

            # Get human input from the terminal
            decision = input("\nYour decision: ").strip()

    # ── SECOND INVOCATION ─────────────────────────────────────────────────
    # Command(resume=decision) tells LangGraph to resume the paused graph
    # and pass "decision" as the return value of interrupt() inside
    # await_human_approval. The graph picks up from exactly where it stopped.
    # ─────────────────────────────────────────────────────────────────────
    final_state = graph.invoke(
        Command(resume=decision),
        config=config
    )

    # Show the final result
    print(f"\n{'='*60}")
    print("FINAL RESULT:")
    print("="*60)
    print(final_state["final_result"])
    return final_state["final_result"]


# =============================================================================
# STEP 9 — DEMO: TWO SCENARIOS
# =============================================================================

if __name__ == "__main__":

    print("\n" + "="*60)
    print("DEMO: HUMAN APPROVAL CHECKPOINT")
    print("When prompted, type 'approve' or 'reject' and press Enter")
    print("="*60)

    # Using the service contract — it has the most interesting clauses to flag
    run_with_approval(
        document_path="../shared/sample_docs/sample_contract.txt",
        thread_id="approval-demo-1"   # change this ID between runs to start fresh
    )

    # ─────────────────────────────────────────────────────────────────────
    # TO DEMO SCENARIO B (rejection):
    # Run again but type "reject" when prompted, using a different thread_id.
    # Example:
    #
    # run_with_approval(
    #     document_path="../shared/sample_docs/sample_contract.txt",
    #     thread_id="approval-demo-2"   # different ID = fresh start
    # )
    # ─────────────────────────────────────────────────────────────────────
