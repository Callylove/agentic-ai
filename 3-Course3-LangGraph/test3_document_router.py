# =============================================================================
# COURSE 3 — TEST 3: DOCUMENT ROUTING AGENT
# =============================================================================
# WHAT THIS DOES:
#   A LangGraph agent that reads a legal document, classifies what type it is,
#   and automatically routes it to a DIFFERENT workflow depending on the type.
#
#   Three document types → three different processing workflows:
#   - NDA          → extracts parties, confidentiality terms, duration
#   - SERVICE_CONTRACT → extracts deliverables, payment terms, obligations
#   - INVOICE      → extracts vendor, client, line items, amounts, due date
#
#   You do NOT manually select the workflow. The agent decides automatically.
#
# KEY CONCEPT — CONDITIONAL EDGES (ROUTING):
#   After the classify_document node, we use add_conditional_edges() to
#   "fork" the graph. The route_document() function reads the detected
#   document type from the state and returns the name of the next node to run.
#   This is the core of the routing pattern.
#
# HOW TO RUN:
#   python test3_document_router.py
#
# ON DEMO DAY:
#   Instructor hands you 3 documents. Put each file path in the docs list
#   at the bottom. Run the script — the agent classifies and routes each one.
# =============================================================================

import os
from typing import TypedDict, Literal
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langchain_openai import ChatOpenAI

load_dotenv()

llm = ChatOpenAI(model="gpt-4o", temperature=0)


# =============================================================================
# STEP 1 — DEFINE THE STATE
# =============================================================================

class DocumentState(TypedDict):
    document_text: str       # the full text of the document
    document_type: str       # filled in by classify_document — e.g. "NDA"
    workflow_result: str     # filled in by whichever processing node runs


# =============================================================================
# STEP 2 — CLASSIFIER NODE
# =============================================================================
# This node reads the start of the document and decides which type it is.
# It writes its answer into state["document_type"].
# The routing function (Step 4) then reads that field to decide where to go next.
# =============================================================================

def classify_document(state: DocumentState) -> dict:
    """
    Reads the first 1000 characters of the document and classifies it.
    Returns a dict updating only the document_type field.
    """
    prompt = (
        "Read the beginning of this legal document and identify its type.\n"
        "You must reply with EXACTLY ONE of these three words — nothing else:\n"
        "NDA\n"
        "SERVICE_CONTRACT\n"
        "INVOICE\n\n"
        f"Document (first 1000 characters):\n{state['document_text'][:1000]}\n\n"
        "Document type:"
    )

    response = llm.invoke(prompt)
    doc_type = response.content.strip().upper()

    # Safety check — if the LLM returns something unexpected, default gracefully
    if doc_type not in ["NDA", "SERVICE_CONTRACT", "INVOICE"]:
        print(f"WARNING: Unexpected classification '{doc_type}'. Defaulting to SERVICE_CONTRACT.")
        doc_type = "SERVICE_CONTRACT"

    print(f"\n>>> Document classified as: {doc_type}")
    return {"document_type": doc_type}


# =============================================================================
# STEP 3 — THREE WORKFLOW NODES (one per document type)
# =============================================================================
# Only ONE of these three nodes will run for any given document.
# Which one runs is decided by the routing function in Step 4.
# =============================================================================

def process_nda(state: DocumentState) -> dict:
    """
    NDA-specific workflow.
    Extracts the key information that matters most in a non-disclosure agreement.
    """
    prompt = (
        "This is a Non-Disclosure Agreement (NDA). "
        "Extract and clearly present the following information:\n\n"
        "1. PARTIES — Who is the Disclosing Party and who is the Receiving Party?\n"
        "2. CONFIDENTIALITY OBLIGATION — What exactly must be kept confidential?\n"
        "3. PERMITTED USE — What is the confidential information allowed to be used for?\n"
        "4. DURATION — How long does the confidentiality obligation last?\n"
        "5. EXCEPTIONS — What information is NOT covered by the NDA?\n"
        "6. GOVERNING LAW — Which country/jurisdiction's law applies?\n\n"
        f"Document:\n{state['document_text']}"
    )
    result = llm.invoke(prompt)
    return {"workflow_result": f"NDA ANALYSIS\n{'='*40}\n{result.content}"}


def process_contract(state: DocumentState) -> dict:
    """
    Service contract-specific workflow.
    Extracts the key commercial and legal terms from a service agreement.
    """
    prompt = (
        "This is a Service Contract. "
        "Extract and clearly present the following information:\n\n"
        "1. PARTIES — Who is the Service Provider and who is the Client?\n"
        "2. SERVICES — What services are being delivered?\n"
        "3. DELIVERY — What are the key deadlines or milestones?\n"
        "4. PAYMENT — What are the fees and payment terms?\n"
        "5. INTELLECTUAL PROPERTY — Who owns the work produced?\n"
        "6. TERMINATION — How and when can either party exit the contract?\n"
        "7. LIABILITY — What are the limits on liability?\n\n"
        f"Document:\n{state['document_text']}"
    )
    result = llm.invoke(prompt)
    return {"workflow_result": f"SERVICE CONTRACT ANALYSIS\n{'='*40}\n{result.content}"}


def process_invoice(state: DocumentState) -> dict:
    """
    Invoice-specific workflow.
    Extracts the financial and administrative details from an invoice.
    """
    prompt = (
        "This is an Invoice. "
        "Extract and clearly present the following information:\n\n"
        "1. INVOICE NUMBER and DATE\n"
        "2. VENDOR — Name, address, contact\n"
        "3. CLIENT — Name, address, contact\n"
        "4. LINE ITEMS — List each item with its amount\n"
        "5. SUBTOTAL, VAT/TAX, and TOTAL DUE\n"
        "6. PAYMENT DUE DATE\n"
        "7. PAYMENT INSTRUCTIONS — bank details or payment method\n"
        "8. LATE PAYMENT TERMS (if any)\n\n"
        f"Document:\n{state['document_text']}"
    )
    result = llm.invoke(prompt)
    return {"workflow_result": f"INVOICE ANALYSIS\n{'='*40}\n{result.content}"}


# =============================================================================
# STEP 4 — ROUTING FUNCTION
# =============================================================================
# This function is NOT a node — it is a routing function used in
# add_conditional_edges(). It reads document_type from the state
# and returns the NAME of the next node to run.
#
# LangGraph then uses that name to look up the edge in the dict
# you provide to add_conditional_edges().
# =============================================================================

def route_document(
    state: DocumentState
) -> Literal["process_nda", "process_contract", "process_invoice"]:
    """
    Reads the document_type from state and returns the next node name.
    This is the "fork" in the road — each document type takes a different path.
    """
    route_map = {
        "NDA": "process_nda",
        "SERVICE_CONTRACT": "process_contract",
        "INVOICE": "process_invoice"
    }
    return route_map[state["document_type"]]


# =============================================================================
# STEP 5 — BUILD THE GRAPH
# =============================================================================

builder = StateGraph(DocumentState)

# Register all nodes
builder.add_node("classify_document", classify_document)
builder.add_node("process_nda", process_nda)
builder.add_node("process_contract", process_contract)
builder.add_node("process_invoice", process_invoice)

# Graph always starts at classify_document
builder.add_edge(START, "classify_document")

# After classify_document, call route_document() to decide which node runs next.
# The dict maps the string returned by route_document() to the actual node name.
builder.add_conditional_edges(
    "classify_document",     # source node
    route_document,          # routing function — returns "process_nda" / etc.
    {
        "process_nda":      "process_nda",
        "process_contract": "process_contract",
        "process_invoice":  "process_invoice"
    }
)

# All three processing nodes lead to END
builder.add_edge("process_nda", END)
builder.add_edge("process_contract", END)
builder.add_edge("process_invoice", END)

graph = builder.compile()


# =============================================================================
# STEP 6 — RUNNER FUNCTION
# =============================================================================

def run_router(document_path: str) -> str:
    """
    Reads a document, runs the full routing graph, and returns the analysis result.
    """
    with open(document_path, "r", encoding="utf-8") as f:
        text = f.read()

    result = graph.invoke({"document_text": text})
    return result["workflow_result"]


# =============================================================================
# STEP 7 — DEMO RUNNER
# =============================================================================

if __name__ == "__main__":

    # All 3 document types — the agent classifies and routes each one automatically
    docs = [
        "../shared/sample_docs/sample_nda.txt",
        "../shared/sample_docs/sample_contract.txt",
        "../shared/sample_docs/sample_invoice.txt"
    ]

    for doc_path in docs:
        print("\n" + "="*60)
        print(f"INPUT: {doc_path}")
        print("="*60)
        result = run_router(doc_path)
        print(result)
