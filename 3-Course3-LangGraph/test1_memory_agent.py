# =============================================================================
# COURSE 3 — TEST 1: MEMORY AGENT (BUILDS RUNNING SUMMARY ACROSS INPUTS)
# =============================================================================
# WHAT THIS DOES:
#   A LangGraph agent that reads contract clauses ONE AT A TIME and builds
#   a growing summary. Each new clause is ADDED to the existing summary —
#   it never forgets what it already processed.
#
#   After 3 clauses:
#   - The summary covers all 3 clauses
#   - Earlier clauses are still referenced in the final output
#   - The agent never restarted or forgot anything
#
# KEY CONCEPT — WHY LANGGRAPH:
#   Normal LLM calls are stateless — every call starts fresh.
#   LangGraph + MemorySaver solves this by saving the agent's state
#   between calls using a "checkpointer". Same thread_id = same memory.
#
# HOW TO RUN:
#   python test1_memory_agent.py
#
# ON DEMO DAY:
#   Instructor gives you 3 clauses one at a time.
#   Paste each into clause1, clause2, clause3 at the bottom and run.
#   The instructor watches the summary grow with each new clause.
# =============================================================================

import os
from typing import TypedDict, Annotated
import operator
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_openai import ChatOpenAI

load_dotenv()

# The LLM that will do the summarising
llm = ChatOpenAI(model="gpt-4o", temperature=0)


# =============================================================================
# STEP 1 — DEFINE THE STATE
# =============================================================================
# In LangGraph, "state" is the shared memory that flows through the entire graph.
# Every node reads from the state and writes updates back to it.
#
# KEY CONCEPT — Annotated[list, operator.add]:
#   This is a LangGraph "reducer". It means that when a node writes to
#   clauses_seen, LangGraph APPENDS to the existing list instead of replacing it.
#   Without this, every write would overwrite the whole list.
# =============================================================================

class ContractMemoryState(TypedDict):
    # Grows with every clause — never resets. Uses the append reducer.
    clauses_seen: Annotated[list[str], operator.add]

    # The current running summary — gets updated (replaced) on each call
    running_summary: str

    # The new clause we are processing right now
    new_clause: str


# =============================================================================
# STEP 2 — DEFINE THE PROCESSING NODE
# =============================================================================
# A "node" in LangGraph is just a function that:
#   - receives the current state as input
#   - does some work (calls the LLM here)
#   - returns a dict of the fields it wants to update in the state
#
# The node does NOT return the full state — only what changed.
# =============================================================================

def process_clause(state: ContractMemoryState) -> dict:
    """
    Reads the new clause and the existing summary,
    then updates the summary to include the new clause.
    """

    existing_summary = state.get("running_summary", "")
    new_clause = state["new_clause"]

    # Choose the right prompt depending on whether we already have a summary
    if existing_summary:
        # We already have content — tell the LLM to ADD to it, not replace it
        prompt = f"""You are building a running summary of a legal contract.

Here is what you have summarised so far:
{existing_summary}

Here is a new clause from the same contract:
{new_clause}

Update the summary to include this new clause.
IMPORTANT:
- Keep ALL information from the existing summary — do not drop or forget anything
- Add the key points from the new clause
- Write the complete updated summary as a single flowing piece of text
- Do not use bullet points — write in clear paragraphs

Write the updated summary:"""
    else:
        # First clause — start fresh
        prompt = f"""You are starting a running summary of a legal contract.

Here is the first clause:
{new_clause}

Write a brief, clear summary of what this clause says and why it matters:"""

    response = llm.invoke(prompt)
    clause_number = len(state.get("clauses_seen", [])) + 1

    # Show progress in the terminal
    print(f"\n{'─'*50}")
    print(f"Summary after clause {clause_number}:")
    print('─'*50)
    print(response.content)

    # Return only the fields that changed
    # clauses_seen uses the append reducer, so [new_clause] gets ADDED to the list
    return {
        "running_summary": response.content,
        "clauses_seen": [new_clause]   # this appends — it does not replace
    }


# =============================================================================
# STEP 3 — BUILD THE GRAPH
# =============================================================================
# A LangGraph "graph" defines:
#   - What nodes exist (process_clause)
#   - How they connect (START → process_clause → END)
#
# For this test the graph is simple — one node.
# The memory comes from the MemorySaver checkpointer, not from extra nodes.
# =============================================================================

builder = StateGraph(ContractMemoryState)

# Register the node
builder.add_node("process_clause", process_clause)

# Connect the edges: START → process_clause → END
builder.add_edge(START, "process_clause")
builder.add_edge("process_clause", END)

# =============================================================================
# MemorySaver is the checkpointer — it saves the state after every run.
# When you call graph.invoke() with the same thread_id again,
# LangGraph loads the saved state automatically so the agent remembers
# what it already processed.
# =============================================================================
checkpointer = MemorySaver()
graph = builder.compile(checkpointer=checkpointer)


# =============================================================================
# STEP 4 — RUNNER FUNCTION
# =============================================================================
# The thread_id is like a "session ID". Using the same thread_id across
# multiple calls is what gives the agent its memory.
# If you changed the thread_id, it would start fresh.
# =============================================================================

# This config is passed to every graph.invoke() call
# The thread_id "contract-demo-session" is our memory key
THREAD_CONFIG = {"configurable": {"thread_id": "contract-demo-session"}}


def feed_clause(clause: str) -> str:
    """
    Feeds one clause to the agent and returns the updated running summary.
    Call this once per clause, using the same THREAD_CONFIG each time.
    """
    result = graph.invoke(
        {
            "new_clause": clause,
            "clauses_seen": [],         # starts empty — the reducer handles accumulation
            "running_summary": ""       # empty on first call; loaded from memory on later calls
        },
        config=THREAD_CONFIG            # same thread = same memory
    )
    return result["running_summary"]


# =============================================================================
# STEP 5 — DEMO RUNNER
# =============================================================================

if __name__ == "__main__":

    # ── CLAUSE 1 ──────────────────────────────────────────────────────────────
    # CHANGE THESE to the clauses the instructor gives you on demo day
    clause1 = """
    Section 2.1 — Confidentiality:
    Both parties agree to keep all shared information strictly confidential for
    a period of 5 years from the date of signing. Neither party may disclose,
    share, or publish any confidential information without prior written consent
    from the other party. This obligation survives termination of the agreement.
    """

    # ── CLAUSE 2 ──────────────────────────────────────────────────────────────
    clause2 = """
    Section 4.3 — Payment Terms:
    The client agrees to pay all invoices within 30 days of receipt.
    Late payments will incur a 2% monthly interest charge calculated from
    the due date. All payments must be made in GBP via bank transfer to the
    account specified in Schedule A. Disputed invoices must be raised in writing
    within 10 business days of receipt.
    """

    # ── CLAUSE 3 ──────────────────────────────────────────────────────────────
    clause3 = """
    Section 7.1 — Termination:
    Either party may terminate this agreement with 90 days written notice.
    In the event of a material breach, the non-breaching party may terminate
    immediately. Upon termination, all confidential materials must be returned
    or destroyed within 14 days. Outstanding invoices become immediately payable
    upon termination regardless of the 30-day payment terms.
    """

    print("\n" + "="*60)
    print("DEMO: MEMORY AGENT — BUILDING RUNNING SUMMARY ACROSS 3 CLAUSES")
    print("="*60)

    print("\n>>> Feeding Clause 1...")
    feed_clause(clause1)

    print("\n>>> Feeding Clause 2...")
    feed_clause(clause2)

    print("\n>>> Feeding Clause 3...")
    final_summary = feed_clause(clause3)

    print("\n" + "="*60)
    print("FINAL SUMMARY (covers all 3 clauses):")
    print("="*60)
    print(final_summary)
