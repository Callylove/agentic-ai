# =============================================================================
# COURSE 2 — TEST 2: 3-AGENT RESEARCHER / WRITER / REVIEWER TEAM
# =============================================================================
# WHAT THIS DOES:
#   Three agents work in a pipeline:
#   Agent 1 (Researcher) — searches the web and gathers facts on a given topic
#   Agent 2 (Writer)     — takes the research and writes a structured summary draft
#   Agent 3 (Reviewer)   — reads the draft, finds weaknesses, and rewrites it better
#
#   The Reviewer's output must be NOTICEABLY better than the Writer's draft.
#   That is the whole point of having 3 agents instead of 1.
#
# SETUP NEEDED:
#   You need a FREE Serper API key from serper.dev
#   Add it to your .env file as: SERPER_API_KEY=your-key-here
#
# HOW TO RUN:
#   python test2_3agent_team.py
#
# ON DEMO DAY:
#   Replace the topic variable at the bottom with the instructor's topic.
# =============================================================================

import os
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process
from crewai_tools import SerperDevTool  # this gives agents the ability to search the web

load_dotenv()

# =============================================================================
# STEP 1 — SET UP THE WEB SEARCH TOOL
# =============================================================================
# SerperDevTool lets an agent search Google (via the Serper API).
# We only give this tool to the Researcher — the Writer and Reviewer don't need it.
# =============================================================================

search_tool = SerperDevTool()


# =============================================================================
# STEP 2 — DEFINE ALL 3 AGENTS
# =============================================================================

researcher = Agent(
    role="Legal Industry Researcher",

    goal=(
        "Research the given topic thoroughly and return accurate, detailed findings "
        "with at least 5 specific facts, statistics, or key developments"
    ),

    backstory=(
        "You are a specialist researcher for a top-tier law firm. You are meticulous "
        "and only report facts you can verify. You focus on what is most relevant to "
        "legal professionals — regulatory changes, court decisions, industry trends, "
        "and financial figures. You present your findings as a clear, detailed bullet list."
    ),

    # Only the Researcher gets the search tool
    tools=[search_tool],

    verbose=True,
    llm="gpt-4o"
)

writer = Agent(
    role="Legal Content Writer",

    goal=(
        "Turn research notes into a well-structured, readable summary of 200-250 words"
    ),

    backstory=(
        "You write for a legal audience. You are clear, precise, and professional. "
        "You structure every piece with an introduction, a body, and a conclusion. "
        "You never invent facts — you only work from the research provided to you."
    ),

    # No search tool — the writer only works with what the researcher found
    verbose=True,
    llm="gpt-4o"
)

reviewer = Agent(
    role="Senior Legal Editor",

    goal=(
        "Review a draft summary, identify every weakness, and produce a final version "
        "that is clearly more accurate, complete, and well-structured than the draft"
    ),

    backstory=(
        "You are a senior editor with 20 years of experience in legal publishing. "
        "You have a sharp eye for vague language, missing context, factual gaps, "
        "and poor structure. When you review something, your final version is always "
        "noticeably better — not just cosmetically improved, but substantively stronger."
    ),

    verbose=True,
    llm="gpt-4o"
)


# =============================================================================
# STEP 3 — DEFINE ALL 3 TASKS
# =============================================================================
# Notice how each task passes its output to the next via context=[previous_task].
# This is the pipeline — data flows automatically from one agent to the next.
# =============================================================================

task1_research = Task(
    description=(
        "Research the following topic thoroughly using your web search tool. "
        "Find at least 5 specific facts, recent developments, key statistics, "
        "or significant events. Present your findings as a detailed bullet list.\n\n"
        "Topic: {topic}"
        # {topic} is replaced by whatever you pass into crew.kickoff(inputs={"topic": ...})
    ),
    expected_output=(
        "A detailed bullet list of at least 5 specific, verified facts and developments "
        "on the given topic"
    ),
    agent=researcher
)

task2_write = Task(
    description=(
        "Using the research notes you have been given, write a summary of 200-250 words. "
        "Structure it as follows:\n"
        "- One-sentence introduction stating what the topic is\n"
        "- 3 to 4 body paragraphs covering the key findings\n"
        "- One-sentence conclusion stating the significance\n\n"
        "Write in clear, professional English. Do not invent any information not in the research."
    ),
    expected_output="A 200-250 word structured summary with an introduction, body, and conclusion",
    agent=writer,
    context=[task1_research]  # Writer receives the Researcher's output automatically
)

task3_review = Task(
    description=(
        "Review the draft summary provided to you. Your job is to make it significantly better.\n\n"
        "Check for:\n"
        "1. Factual accuracy — does it match the research notes?\n"
        "2. Missing context — are there important findings from the research not included?\n"
        "3. Vague or unclear sentences — rewrite any that lack precision\n"
        "4. Structure — does it flow logically from introduction to conclusion?\n\n"
        "Rewrite the summary incorporating all improvements. The final version must be "
        "noticeably better than the draft — more accurate, more complete, better structured."
    ),
    expected_output=(
        "A final, polished summary that is clearly superior to the draft — more accurate, "
        "complete, and professionally written"
    ),
    agent=reviewer,
    context=[task2_write]  # Reviewer receives the Writer's draft automatically
)


# =============================================================================
# STEP 4 — BUILD THE CREW AND RUN
# =============================================================================

def run(topic: str) -> str:
    """
    Takes a topic, runs all 3 agents in sequence, and returns the Reviewer's
    polished final output.
    """
    crew = Crew(
        agents=[researcher, writer, reviewer],
        tasks=[task1_research, task2_write, task3_review],
        process=Process.sequential,  # runs in order: research → write → review
        verbose=True
    )

    result = crew.kickoff(inputs={"topic": topic})
    return str(result)


# =============================================================================
# STEP 5 — MAIN ENTRY POINT
# =============================================================================

if __name__ == "__main__":

    # CHANGE THIS to whatever topic the instructor gives you on demo day
    topic = "Recent AI developments affecting the legal industry in 2024 and 2025"

    print("\n" + "="*60)
    print("RUNNING: 3-AGENT RESEARCH / WRITE / REVIEW PIPELINE")
    print(f"Topic: {topic}")
    print("="*60)

    final_output = run(topic)

    print("\n" + "="*60)
    print("FINAL REVIEWED OUTPUT (from Reviewer — Agent 3):")
    print("="*60)
    print(final_output)
