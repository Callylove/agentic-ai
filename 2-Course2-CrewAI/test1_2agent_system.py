# =============================================================================
# COURSE 2 — TEST 1: 2-AGENT SYSTEM
# =============================================================================
# WHAT THIS DOES:
#   Two AI agents work in sequence automatically.
#   Agent 1 (FactExtractor) reads a paragraph and pulls out every key fact.
#   Agent 2 (Summarizer) receives those facts and writes exactly 3 bullet points.
#   You do nothing between the two agents — the handoff is automatic.
#
# HOW TO RUN:
#   python test1_2agent_system.py
#
# ON DEMO DAY:
#   Replace the text inside test_paragraph with the paragraph the instructor gives you.
#   Run the script. Both agents fire automatically.
# =============================================================================

import os
from dotenv import load_dotenv  # reads your API keys from the .env file
from crewai import Agent, Task, Crew, Process

# Load the .env file so OPENAI_API_KEY is available to the agents
load_dotenv()


# =============================================================================
# STEP 1 — DEFINE AGENT 1: THE FACT EXTRACTOR
# =============================================================================
# An Agent in CrewAI is like hiring a person for a specific job.
# You give them a role (job title), a goal (what they must achieve),
# and a backstory (experience that shapes how they work).
# =============================================================================

fact_extractor = Agent(
    role="Fact Extractor",

    # This is what the agent is trying to achieve on every task
    goal="Read a paragraph of text and identify every key fact it contains",

    # The backstory shapes the agent's behaviour and tone
    backstory=(
        "You are precise and methodical. You read text carefully and pull out "
        "every meaningful fact — names, numbers, dates, events, and statements "
        "of fact. You never summarise or add opinions. You only list what is "
        "explicitly stated. You present facts as a clean numbered list."
    ),

    # verbose=True means you will see what the agent is thinking in the terminal
    verbose=True,

    # The language model that powers this agent
    llm="gpt-4o"
)


# =============================================================================
# STEP 2 — DEFINE AGENT 2: THE SUMMARIZER
# =============================================================================

summarizer = Agent(
    role="Executive Summarizer",

    goal="Receive a list of facts and write a professional 3-bullet executive summary",

    backstory=(
        "You write concise, high-impact summaries for senior executives who have "
        "very little time to read. You always produce EXACTLY 3 bullet points — "
        "no more, no less. Each bullet is one clear sentence. You choose the 3 "
        "most significant and impactful facts. You start each bullet with a dash (-)."
    ),

    verbose=True,
    llm="gpt-4o"
)


# =============================================================================
# STEP 3 — DEFINE THE TASKS
# =============================================================================
# A Task is the actual instruction given to an agent.
# Think of it as the brief you hand to an employee.
#
# KEY CONCEPT — context=[task1]:
#   This is what connects the two agents together.
#   When task2 has context=[task1], CrewAI automatically passes
#   the output from task1 into task2 as additional input.
#   This is the "handoff" — you do not write any code to move data between agents.
# =============================================================================

task1 = Task(
    description=(
        "Extract all key facts from the following paragraph. "
        "Present them as a numbered list. Do not summarise — just list the facts "
        "exactly as they appear. Include every name, number, date, and event mentioned.\n\n"
        "Paragraph: {text}"
        # {text} is a placeholder — it gets replaced with the real paragraph
        # when you call crew.kickoff(inputs={"text": your_paragraph})
    ),
    expected_output="A numbered list of every key fact found in the paragraph",
    agent=fact_extractor  # this task is assigned to Agent 1
)

task2 = Task(
    description=(
        "Using the list of facts you have been given, write an executive summary "
        "with EXACTLY 3 bullet points. Each bullet must be one clear, concise sentence. "
        "Start each bullet with a dash (-). "
        "Choose the 3 most significant facts. Do not add any information not in the list."
    ),
    expected_output="Exactly 3 bullet points starting with dashes, based on the provided facts",
    agent=summarizer,       # this task is assigned to Agent 2
    context=[task1]         # <-- THIS IS THE HANDOFF. Task1's output feeds into Task2.
)


# =============================================================================
# STEP 4 — CREATE THE CREW AND RUN IT
# =============================================================================
# A Crew is the team. You tell it which agents are on the team,
# which tasks to do, and in what order (Process.sequential = one after another).
# =============================================================================

def run(paragraph: str) -> str:
    """
    Takes a paragraph of text, runs both agents, and returns the 3-bullet summary.
    Call this function with any paragraph you want to process.
    """
    crew = Crew(
        agents=[fact_extractor, summarizer],
        tasks=[task1, task2],

        # sequential means task1 runs first, then task2 — in that exact order
        process=Process.sequential,

        verbose=True  # shows you each agent's thinking in the terminal
    )

    # kickoff() starts the whole process
    # inputs={"text": paragraph} replaces the {text} placeholder in task1's description
    result = crew.kickoff(inputs={"text": paragraph})

    return str(result)


# =============================================================================
# STEP 5 — MAIN ENTRY POINT
# =============================================================================
# This block only runs when you execute this file directly.
# Replace test_paragraph with the instructor's paragraph on demo day.
# =============================================================================

if __name__ == "__main__":

    # CHANGE THIS to the paragraph the instructor gives you on demo day
    test_paragraph = """
    OpenAI was founded in December 2015 by Sam Altman, Elon Musk, Greg Brockman,
    Ilya Sutskever, and others, with an initial funding commitment of $1 billion.
    The organisation was established as a non-profit with the stated mission of
    ensuring that artificial general intelligence benefits all of humanity.
    In 2019, OpenAI transitioned to a capped-profit model. The company released
    ChatGPT in November 2022, which reached 1 million users within 5 days of launch,
    making it the fastest-growing consumer application in history at the time.
    In January 2023, Microsoft announced a $10 billion investment in OpenAI.
    OpenAI's annualised revenue was estimated at $3.4 billion by the end of 2024.
    """

    print("\n" + "="*60)
    print("RUNNING: 2-AGENT FACT EXTRACTION + SUMMARY SYSTEM")
    print("="*60)

    final_output = run(test_paragraph)

    print("\n" + "="*60)
    print("FINAL 3-BULLET SUMMARY:")
    print("="*60)
    print(final_output)
