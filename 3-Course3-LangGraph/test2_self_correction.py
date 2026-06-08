# =============================================================================
# COURSE 3 — TEST 2: SELF-CORRECTION LOOP AGENT
# =============================================================================
# WHAT THIS DOES:
#   An agent that:
#   1. Generates a response to a question
#   2. Scores its own response from 1 to 10
#   3. If the score is BELOW the threshold (7 by default) — rewrites it
#   4. Keeps looping until the score is good enough or it hits 3 attempts
#
#   You demonstrate TWO scenarios:
#   Scenario A — agent scores high first time, stops immediately
#   Scenario B — agent scores low first time, rewrites at least once
#
# KEY CONCEPT — CONDITIONAL EDGES:
#   After the evaluate node, the graph makes a decision:
#   - Score >= threshold → go to END
#   - Score < threshold  → go back to generate (loop)
#   This decision is made by the "decide" function, which returns a string
#   that LangGraph uses to choose the next node.
#
# HOW TO RUN:
#   python test2_self_correction.py
# =============================================================================

import os
from typing import TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langchain_openai import ChatOpenAI

load_dotenv()

# Using temperature=0.7 so rewrites are genuinely different from the first attempt
llm = ChatOpenAI(model="gpt-4o", temperature=0.7)


# =============================================================================
# STEP 1 — DEFINE THE STATE
# =============================================================================

class ReflectionState(TypedDict):
    input_text: str       # the question or request — never changes
    output: str           # the agent's current best response
    score: int            # self-assigned score from 1 to 10
    reasoning: str        # why the agent gave that score
    iterations: int       # how many attempts have been made so far
    threshold: int        # minimum acceptable score (you set this — default 7)


# =============================================================================
# STEP 2 — DEFINE THE THREE NODES
# =============================================================================
# Node 1: generate — produces or rewrites the response
# Node 2: evaluate — scores the response and explains why
# Node 3: decide   — this is a routing function, not a full node
#                    it reads the score and decides what happens next
# =============================================================================

def generate(state: ReflectionState) -> dict:
    """
    Generates a response. If this is a rewrite attempt,
    it tells the LLM what was wrong the first time so it can do better.
    """
    iteration = state.get("iterations", 0) + 1
    previous_output = state.get("output", "")
    previous_reasoning = state.get("reasoning", "")

    if previous_output and previous_reasoning:
        # This is a rewrite — give the LLM context on exactly what to improve
        prompt = (
            f"You previously wrote this response:\n"
            f"{previous_output}\n\n"
            f"Your self-evaluation scored it {state['score']}/10 because:\n"
            f"{previous_reasoning}\n\n"
            f"Rewrite your response to address those specific weaknesses. "
            f"Make it significantly better — more complete, more accurate, "
            f"and more clearly written.\n\n"
            f"Original request: {state['input_text']}\n\n"
            f"Improved response:"
        )
    else:
        # First attempt — straight response
        prompt = (
            f"Please respond to the following request clearly and completely:\n\n"
            f"{state['input_text']}\n\n"
            f"Response:"
        )

    response = llm.invoke(prompt)

    # Show what the agent produced in the terminal
    print(f"\n{'─'*50}")
    print(f"ATTEMPT {iteration} — Generated output:")
    print('─'*50)
    # Show up to 400 characters to avoid flooding the terminal
    preview = response.content[:400] + "..." if len(response.content) > 400 else response.content
    print(preview)

    return {
        "output": response.content,
        "iterations": iteration
    }


def evaluate(state: ReflectionState) -> dict:
    """
    Scores the agent's own output from 1 to 10 and gives a reason.
    This is the "reflection" step — the agent critiques itself.
    """
    prompt = (
        f"You are evaluating the quality of a response to the request below.\n\n"
        f"Original request:\n{state['input_text']}\n\n"
        f"Response to evaluate:\n{state['output']}\n\n"
        f"Score this response from 1 to 10 using this scale:\n"
        f"1-4: Poor — incomplete, inaccurate, or unclear\n"
        f"5-6: Acceptable — covers the basics but missing detail or precision\n"
        f"7-8: Good — clear, complete, and accurate\n"
        f"9-10: Excellent — comprehensive, precise, and well-structured\n\n"
        f"Reply in EXACTLY this format — nothing else:\n"
        f"SCORE: [number between 1 and 10]\n"
        f"REASON: [one sentence explaining the score]"
    )

    response = llm.invoke(prompt)

    # Parse the score and reason from the LLM's response
    score = 5       # default if parsing fails
    reason = "No reason given"

    for line in response.content.strip().split("\n"):
        if line.startswith("SCORE:"):
            try:
                score = int(line.replace("SCORE:", "").strip())
            except ValueError:
                pass  # keep the default if parsing fails
        if line.startswith("REASON:"):
            reason = line.replace("REASON:", "").strip()

    print(f"\n>>> Self-score: {score}/10 | {reason}")

    return {"score": score, "reasoning": reason}


def decide(state: ReflectionState) -> str:
    """
    This is a ROUTING function — it reads the state and returns a string
    that tells LangGraph which node to go to next.

    Returning "end" → goes to END (graph stops)
    Returning "rewrite" → goes back to "generate" (loop continues)
    """
    if state["score"] >= state["threshold"]:
        print(f"\n✓ Score {state['score']}/10 meets threshold {state['threshold']}. Stopping.")
        return "end"
    elif state["iterations"] >= 3:
        # Safety cap — stop after 3 attempts no matter what
        print(f"\n⚠ Reached maximum attempts. Final score: {state['score']}/10.")
        return "end"
    else:
        print(f"\n✗ Score {state['score']}/10 is below threshold {state['threshold']}. Rewriting...")
        return "rewrite"


# =============================================================================
# STEP 3 — BUILD THE GRAPH
# =============================================================================

builder = StateGraph(ReflectionState)

# Register the two main nodes
builder.add_node("generate", generate)
builder.add_node("evaluate", evaluate)

# The graph always starts at "generate"
builder.add_edge(START, "generate")

# After "generate", always go to "evaluate"
builder.add_edge("generate", "evaluate")

# After "evaluate", use the decide() function to choose what happens next.
# add_conditional_edges means: call decide(state), then use the returned
# string to look up the next node in the dictionary below.
builder.add_conditional_edges(
    "evaluate",
    decide,
    {
        "end": END,           # if decide() returns "end"    → stop
        "rewrite": "generate" # if decide() returns "rewrite" → go back to generate
    }
)

graph = builder.compile()


# =============================================================================
# STEP 4 — RUNNER FUNCTION
# =============================================================================

def run(input_text: str, threshold: int = 7) -> dict:
    """
    Runs the self-correction loop on the given input.

    Args:
        input_text: The question or request for the agent to answer
        threshold:  Minimum acceptable score (1-10). Default is 7.
                    Set higher to force more rewrites.

    Returns:
        The final state dict containing: output, score, iterations, reasoning
    """
    initial_state = {
        "input_text": input_text,
        "output": "",
        "score": 0,
        "reasoning": "",
        "iterations": 0,
        "threshold": threshold
    }
    return graph.invoke(initial_state)


# =============================================================================
# STEP 5 — DEMO: TWO SCENARIOS
# =============================================================================

if __name__ == "__main__":

    # ── SCENARIO A ────────────────────────────────────────────────────────────
    # Clear, specific question → agent should score well on the first attempt
    # ─────────────────────────────────────────────────────────────────────────
    print("\n" + "="*60)
    print("SCENARIO A — Expected to PASS on first attempt")
    print("(clear question, threshold = 7)")
    print("="*60)

    result_a = run(
        input_text="List 3 key legal differences between an NDA and a service contract.",
        threshold=7
    )
    print(f"\nFINAL RESULT — Score: {result_a['score']}/10 | Attempts: {result_a['iterations']}")
    print("\nFinal output:")
    print(result_a["output"])


    # ── SCENARIO B ────────────────────────────────────────────────────────────
    # Set threshold to 9 so the agent almost certainly has to rewrite at least once.
    # This makes the rewrite demo reliable — the first attempt rarely scores 9+.
    # ─────────────────────────────────────────────────────────────────────────
    print("\n\n" + "="*60)
    print("SCENARIO B — Expected to REWRITE at least once")
    print("(high threshold = 9, forces the correction loop to fire)")
    print("="*60)

    result_b = run(
        input_text="Explain the key legal risks in a service contract from the client's perspective.",
        threshold=9   # high threshold makes a rewrite very likely
    )
    print(f"\nFINAL RESULT — Score: {result_b['score']}/10 | Attempts: {result_b['iterations']}")
    print("\nFinal output:")
    print(result_b["output"])
