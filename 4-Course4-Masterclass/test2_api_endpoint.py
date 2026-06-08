# =============================================================================
# COURSE 4 — TEST 2: LIVE API ENDPOINT
# =============================================================================
# WHAT THIS DOES:
#   Wraps the legal document engine (Course 2, Test 3) in a web API server.
#   Anyone on the internet can send a document to a URL and get a structured
#   JSON response back — without the code running only on your laptop.
#
#   This is what allows Rumesh to call your agent from n8n.
#
# TECH STACK:
#   FastAPI — a Python web framework that creates the API endpoint
#   Uvicorn — the web server that runs FastAPI
#   ngrok   — tunnels your local server to a public internet URL
#
# HOW TO RUN:
#   Step 1: python test2_api_endpoint.py
#   Step 2: In a second terminal: ngrok http 8000
#   Step 3: Copy the ngrok URL (e.g. https://abc123.ngrok-free.app)
#   Step 4: Give that URL to Rumesh for n8n
#
# HOW TO TEST BEFORE RUMESH:
#   While the server is running, open a browser and go to:
#   http://localhost:8000/docs
#   This opens FastAPI's built-in test UI (Swagger) — test the endpoint there first.
#
# WHAT RUMESH SETS UP IN n8n:
#   Node type: HTTP Request
#   Method: POST
#   URL: https://[your-ngrok-url]/analyze
#   Body (JSON): { "document_text": "paste the document text here" }
#   The response will be structured JSON from your agent.
# =============================================================================

import os
import sys
import tempfile
from dotenv import load_dotenv

# FastAPI and Uvicorn for the web server
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

# Pydantic defines the shape of request and response data
from pydantic import BaseModel

import uvicorn

# =============================================================================
# IMPORT THE LEGAL ENGINE FROM COURSE 2 TEST 3
# =============================================================================
# We add the parent directory to the path so Python can find the module.
# This means you do NOT rewrite the agent here — you reuse what you already built.
# =============================================================================

sys.path.append(os.path.join(os.path.dirname(__file__), ".."))

from Course2_CrewAI.test3_legal_engine import run_legal_engine  # type: ignore

load_dotenv()


# =============================================================================
# STEP 1 — CREATE THE FASTAPI APP
# =============================================================================
# FastAPI automatically generates documentation at /docs
# That is the test UI you use to check the endpoint before Rumesh does.
# =============================================================================

app = FastAPI(
    title="Legal Document Agent API",
    description=(
        "Sends a legal document to the AI agent and receives a structured analysis. "
        "Identifies document type and extracts the 5 most important clauses."
    ),
    version="1.0.0"
)

# CORS middleware allows n8n (running on a different domain) to call this API.
# Without this, browsers and external services may be blocked.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # allow all origins (fine for demos; restrict in production)
    allow_methods=["*"],
    allow_headers=["*"]
)


# =============================================================================
# STEP 2 — DEFINE REQUEST AND RESPONSE MODELS
# =============================================================================
# These Pydantic models define exactly what the API accepts and returns.
# FastAPI uses them to validate input and auto-generate the docs UI.
# =============================================================================

class DocumentRequest(BaseModel):
    """What the caller must send in the request body."""
    document_text: str  # The full text of the legal document

    # Example shown in the /docs UI to help Rumesh know what to send
    class Config:
        json_schema_extra = {
            "example": {
                "document_text": "NON-DISCLOSURE AGREEMENT\n\nThis agreement is entered into..."
            }
        }


class DocumentResponse(BaseModel):
    """What the API returns in the response body."""
    document_type: str   # e.g. "NDA", "Service Contract", "Invoice"
    raw_output: str      # the full structured output from the agent (all 5 clauses)
    status: str          # "success" or "error"


# =============================================================================
# STEP 3 — THE MAIN ENDPOINT: POST /analyze
# =============================================================================
# This is the URL that Rumesh calls from n8n.
# It receives a document, runs the agent, and returns structured JSON.
# =============================================================================

@app.post(
    "/analyze",
    response_model=DocumentResponse,
    summary="Analyse a legal document",
    description="Send the text of any legal document and receive a structured analysis with document type and 5 key clauses."
)
async def analyze_document(request: DocumentRequest):
    """
    Main endpoint. Receives document text, runs the legal engine, returns results.
    """

    # Validate that we actually got some text
    if not request.document_text.strip():
        raise HTTPException(
            status_code=400,
            detail="document_text cannot be empty. Please provide the full text of the document."
        )

    # The legal engine (test3_legal_engine.py) reads from a file path,
    # so we write the document text to a temporary file and pass that path.
    # The temp file is deleted automatically when we're done.
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".txt",
            delete=False,
            encoding="utf-8"
        ) as temp_file:
            temp_file.write(request.document_text)
            temp_path = temp_file.name

        # Run the legal engine — this calls the CrewAI agent
        print(f"\n[API] Received document — running legal engine...")
        result = run_legal_engine(temp_path)
        print(f"[API] Analysis complete.")

        # Extract the document type from the first line of the result
        doc_type = "UNKNOWN"
        for line in result.split("\n"):
            stripped = line.strip()
            if stripped.startswith("DOCUMENT TYPE:"):
                doc_type = stripped.replace("DOCUMENT TYPE:", "").strip()
                break

        return DocumentResponse(
            document_type=doc_type,
            raw_output=result,
            status="success"
        )

    except Exception as e:
        # If something goes wrong, return a 500 error with the error message
        print(f"[API] ERROR: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Agent error: {str(e)}"
        )

    finally:
        # Always clean up the temp file, even if an error occurred
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)


# =============================================================================
# STEP 4 — HEALTH CHECK ENDPOINT: GET /health
# =============================================================================
# A simple endpoint that returns "running" so Rumesh can confirm the server is up.
# In n8n, he can call GET /health before running the main workflow.
# =============================================================================

@app.get("/health", summary="Health check")
def health_check():
    """Returns a simple status message to confirm the server is running."""
    return {
        "status": "running",
        "agent": "Legal Document Analyser",
        "version": "1.0.0",
        "endpoints": {
            "POST /analyze": "Analyse a legal document",
            "GET /health": "Check server status",
            "GET /docs": "API documentation and test UI"
        }
    }


# =============================================================================
# STEP 5 — ROOT ENDPOINT: GET /
# =============================================================================

@app.get("/", summary="Root")
def root():
    """Welcome message at the root URL."""
    return {
        "message": "Legal Document Agent API is running.",
        "docs": "Visit /docs to test the API in your browser",
        "analyze": "POST /analyze with { 'document_text': '...' } to analyse a document"
    }


# =============================================================================
# STEP 6 — START THE SERVER
# =============================================================================
# host="0.0.0.0" means the server accepts connections from any network interface.
# This is required for ngrok to be able to tunnel to it.
# port=8000 is the standard development port.
# =============================================================================

if __name__ == "__main__":
    print("\n" + "="*60)
    print("LEGAL DOCUMENT AGENT API")
    print("="*60)
    print("Server starting on http://0.0.0.0:8000")
    print()
    print("TEST THE API:")
    print("  Browser test UI: http://localhost:8000/docs")
    print("  Health check:    http://localhost:8000/health")
    print()
    print("EXPOSE PUBLICLY WITH NGROK:")
    print("  Open a second terminal and run: ngrok http 8000")
    print("  Copy the https://...ngrok-free.app URL")
    print("  Give that URL to Rumesh for n8n")
    print("="*60 + "\n")

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=False  # set to True during development if you want auto-reload on file changes
    )
