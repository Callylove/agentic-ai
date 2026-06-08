# =============================================================================
# COURSE 2 — TEST 3: CORE LEGAL DOCUMENT ENGINE
# =============================================================================
# WHAT THIS DOES:
#   One agent reads any legal document, identifies what type it is
#   (NDA, Service Contract, Invoice, General Agreement), and extracts
#   the 5 most important clauses in a clean, structured format.
#
#   This is the FOUNDATION that Course 4 Test 2 (the API endpoint) builds on.
#   Other people on your team will call this engine — so keep the output format
#   consistent and never change the function signature.
#
# HOW TO RUN:
#   python test3_legal_engine.py
#
# ON DEMO DAY:
#   The instructor gives you 3 documents. Put each file path in the docs list
#   at the bottom. Run the script once — it processes all 3 automatically.
#   You do NOT change anything in the code between the 3 documents.
# =============================================================================

import os
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process

load_dotenv()


# =============================================================================
# STEP 1 — DEFINE THE LEGAL ANALYST AGENT
# =============================================================================
# This is a single, powerful agent with deep legal expertise.
# One agent is all we need here — the task is well-defined.
# =============================================================================

legal_analyst = Agent(
    role="Senior Legal Document Analyst",

    goal=(
        "Identify the type of any legal document and extract its 5 most important clauses "
        "in a clean, structured format"
    ),

    backstory=(
        "You are a senior legal analyst with 15 years of experience across multiple "
        "practice areas. You have reviewed thousands of NDAs, service contracts, "
        "invoices, and general agreements. You instantly recognise document types "
        "and you know exactly which clauses carry the most legal and commercial weight. "
        "You are methodical, precise, and always produce clean, structured output."
    ),

    verbose=True,
    llm="gpt-4o"
)


# =============================================================================
# STEP 2 — CREATE THE ANALYSIS TASK
# =============================================================================
# This is a function (not a static object) because the document text
# changes every time — but the instructions stay the same.
# We rebuild the task each time run_legal_engine() is called.
# =============================================================================

def create_analysis_task(document_text: str) -> Task:
    """
    Builds the analysis task for a specific document.
    Called once per document inside run_legal_engine().
    """
    return Task(
        description=f"""
Analyse the legal document below carefully.

You must do TWO things:

1. IDENTIFY THE DOCUMENT TYPE
   Choose one of: NDA, Service Contract, Invoice, General Agreement
   If none of these fit exactly, describe it briefly (e.g. "Employment Agreement")

2. EXTRACT THE 5 MOST IMPORTANT CLAUSES
   Choose the 5 clauses that carry the most legal or commercial weight.
   For each clause, provide:
   - A short title
   - The exact clause text (quote it directly from the document)
   - One sentence explaining why this clause matters

FORMAT YOUR OUTPUT EXACTLY LIKE THIS — do not deviate:

DOCUMENT TYPE: [type here]

CLAUSE 1 — [Title]
Text: [exact clause text from the document]
Why it matters: [one sentence]

CLAUSE 2 — [Title]
Text: [exact clause text]
Why it matters: [one sentence]

CLAUSE 3 — [Title]
Text: [exact clause text]
Why it matters: [one sentence]

CLAUSE 4 — [Title]
Text: [exact clause text]
Why it matters: [one sentence]

CLAUSE 5 — [Title]
Text: [exact clause text]
Why it matters: [one sentence]

DOCUMENT:
{document_text}
""",
        expected_output=(
            "Document type on the first line, followed by exactly 5 clauses "
            "each with a title, text, and explanation, in the specified format"
        ),
        agent=legal_analyst
    )


# =============================================================================
# STEP 3 — THE MAIN RUNNER FUNCTION
# =============================================================================
# This is the function that everything else calls.
# It accepts a file path, reads the document, runs the agent, returns the output.
#
# IMPORTANT: Do not rename this function or change its signature.
# The API endpoint (Course 4 Test 2) imports and calls this exact function.
# =============================================================================

def run_legal_engine(document_path: str) -> str:
    """
    Reads a legal document from the given file path,
    runs the legal analyst agent on it,
    and returns a structured string with the document type and 5 key clauses.

    Args:
        document_path: The full or relative path to a .txt or .pdf file

    Returns:
        A formatted string with DOCUMENT TYPE and CLAUSE 1-5
    """

    # Read the document text from the file
    with open(document_path, "r", encoding="utf-8") as f:
        document_text = f.read()

    # Build the task for this specific document
    task = create_analysis_task(document_text)

    # Create the crew with just this one agent and task
    crew = Crew(
        agents=[legal_analyst],
        tasks=[task],
        process=Process.sequential,
        verbose=True
    )

    # Run the agent and return the result
    result = crew.kickoff()
    return str(result)


# =============================================================================
# STEP 4 — MAIN ENTRY POINT
# =============================================================================
# Processes all 3 sample documents in sequence.
# The code does not change between documents — only the file path changes.
# =============================================================================

if __name__ == "__main__":

    # These are the 3 sample documents we created in shared/sample_docs/
    # On demo day, replace these with the paths to the instructor's documents
    docs = [
        "../shared/sample_docs/sample_nda.txt",
        "../shared/sample_docs/sample_contract.txt",
        "../shared/sample_docs/sample_invoice.txt"
    ]

    for doc_path in docs:
        print("\n" + "="*60)
        print(f"PROCESSING: {doc_path}")
        print("="*60)

        output = run_legal_engine(doc_path)

        print("\nRESULT:")
        print(output)
        print("\n")
