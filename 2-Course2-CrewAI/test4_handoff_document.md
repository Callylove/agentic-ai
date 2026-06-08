# Technical Handoff Document — Legal Document Engine
**Version:** 1.0  
**Author:** Callylove  
**Date:** June 2025  
**File this describes:** `2-Course2-CrewAI/test3_legal_engine.py`

---

## 1. What This Engine Does

This is an AI agent that reads a legal document and produces structured output in seconds. You give it any legal document as a text file, and it automatically identifies what type of document it is and extracts the 5 most important clauses — each with a title, the exact text, and a plain-English explanation of why it matters.

You do not need to tell the agent what kind of document you are giving it. It works that out itself.

---

## 2. What Inputs It Accepts

| Property | Detail |
|---|---|
| **Input type** | A plain text file (`.txt`) or PDF file (`.pdf`) |
| **How to provide it** | Pass the file path as a string to the function |
| **Supported document types** | NDA, Service Contract, Invoice, General Agreement |
| **Maximum document size** | Keep documents under 8,000 words for best results |
| **Language** | English only |

---

## 3. What It Outputs

The engine always returns a single string in this exact format — every time, without exception:

```
DOCUMENT TYPE: NDA

CLAUSE 1 — Confidentiality Obligations
Text: "Orbis agrees to hold all Confidential Information in strict confidence and not
disclose, publish, or disseminate any Confidential Information to any third party
without the prior written consent of Nexus."
Why it matters: This is the core obligation of the NDA — breach of this clause is
what triggers the entire agreement's enforcement.

CLAUSE 2 — Term and Duration
Text: "This Agreement shall remain in full force and effect for a period of FIVE (5)
YEARS from such date."
Why it matters: Defines exactly how long the receiving party is legally bound,
which is critical for assessing ongoing risk exposure.

... (continues through CLAUSE 5)
```

The output always starts with `DOCUMENT TYPE:` on the first line. Every clause follows the same pattern: title, text, explanation.

---

## 4. How to Call It — Exact Code

```python
# Step 1: Import the function
from test3_legal_engine import run_legal_engine

# Step 2: Call it with a file path
result = run_legal_engine("path/to/your/document.txt")

# Step 3: Print or use the result
print(result)
```

That is all you need. Three lines.

If you want to extract just the document type from the result string:

```python
result = run_legal_engine("path/to/your/document.txt")

for line in result.split("\n"):
    if line.startswith("DOCUMENT TYPE:"):
        doc_type = line.replace("DOCUMENT TYPE:", "").strip()
        print(doc_type)  # e.g. "NDA" or "Service Contract"
        break
```

---

## 5. What You Must Never Change or Break

These things keep the engine working for everyone who depends on it:

1. **The function name** — It must always be called `run_legal_engine`. The API endpoint imports it by this exact name.

2. **The function signature** — It must always take exactly one argument: `document_path: str`. Do not add extra parameters.

3. **The output format labels** — The strings `DOCUMENT TYPE:`, `CLAUSE 1 —`, `CLAUSE 2 —` (through `CLAUSE 5`), `Text:`, and `Why it matters:` must always appear in the output exactly as written. Other systems parse these labels to extract data.

4. **The agent's role and backstory** — These shape how the LLM behaves. Changing them changes the quality and format of the output in unpredictable ways.

5. **The OPENAI_API_KEY in your .env file** — The engine calls OpenAI on every run. If the key is missing or expired, the engine will throw an `AuthenticationError` immediately.

---

## 6. Setup Requirements (Before First Use)

1. Make sure you have a `.env` file in the project root containing:
   ```
   OPENAI_API_KEY=your-key-here
   ```

2. Make sure all dependencies are installed:
   ```
   uv sync
   ```
   or
   ```
   pip install crewai python-dotenv
   ```

3. Make sure your document is saved as a `.txt` file and is readable (not password-protected).

---

## 7. Common Errors and How to Fix Them

| Error | What it means | How to fix it |
|---|---|---|
| `AuthenticationError` | Your OpenAI API key is wrong or missing | Check your `.env` file — make sure `OPENAI_API_KEY` is set correctly |
| `FileNotFoundError` | The document path is wrong | Double-check the path. Use forward slashes or raw strings in Python: `r"C:\path\to\file.txt"` |
| Output format looks wrong | Document is too short or not a legal document | Make sure the file contains real legal document text, not just a title |
| `ModuleNotFoundError: crewai` | CrewAI is not installed | Run `uv sync` or `pip install crewai` |

---

## 8. Example — Full Working Call

```python
# This is a complete working example you can copy and run
import sys
sys.path.append("../2-Course2-CrewAI")  # adjust path as needed

from test3_legal_engine import run_legal_engine

result = run_legal_engine("../shared/sample_docs/sample_nda.txt")
print(result)
```

Expected output starts with:
```
DOCUMENT TYPE: NDA

CLAUSE 1 — ...
```
