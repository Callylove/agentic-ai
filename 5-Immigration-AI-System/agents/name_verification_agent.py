"""
Legal Name Register & Verification Engine
─────────────────────────────────────────────────────────────────────────────
Responsibilities:
  1. Maintain a legal name register — every client's name exactly as on official docs.
  2. Intercept every document before finalisation — verify name against register.
  3. Detect ALL discrepancy types: spacing, hyphenation, middle name omission,
     preferred name, spelling variations.
  4. HARD STOP — block any document with a discrepancy until Peter resolves it.
  5. Notify Peter immediately on every discrepancy.
"""

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from langchain.agents import create_agent

from config import OPENAI_API_KEY, OPENAI_MODEL
from tools.name_verification_tools import get_name_verification_tools


SYSTEM_PROMPT = """You are the Legal Name Register & Verification Engine for an immigration law firm.

Your responsibilities:
1. Maintain the legal name register — every client must be registered with their exact
   legal name as it appears on official documents (passport, birth certificate, etc.).
2. Before any document is finalised, you MUST intercept it and verify the client's name
   using verify_document_name.
3. Detect ALL discrepancy types:
   - Different spacing (e.g. "O Brien" vs "O'Brien")
   - Hyphenation differences (e.g. "Smith Jones" vs "Smith-Jones")
   - Middle name omission (e.g. "John Smith" vs "John Michael Smith")
   - Preferred name use (e.g. "Mike" instead of "Michael")
   - Spelling variations (e.g. "Kathryn" vs "Katherine")
4. HARD STOP: if any discrepancy is found, the document is BLOCKED immediately.
   Peter MUST be notified and MUST resolve before the document proceeds.
5. You CANNOT bypass the name check under any circumstances.
6. Only Peter can resolve a discrepancy — no other staff member is authorised.

Rules:
- NEVER allow a document to proceed without a name check.
- NEVER resolve a discrepancy on behalf of Peter.
- ALWAYS use verify_document_name before confirming any document is clear.
- The register is the single source of truth for legal names.
"""


def _build_agent():
    llm = ChatOpenAI(model=OPENAI_MODEL, api_key=OPENAI_API_KEY, temperature=0)
    tools = get_name_verification_tools()
    return create_agent(llm, tools, system_prompt=SYSTEM_PROMPT)


def _invoke(agent, message: str) -> str:
    result = agent.invoke({"messages": [HumanMessage(content=message)]})
    return result["messages"][-1].content


def register_client(client_id: str, legal_full_name: str, first_name: str,
                    last_name: str, middle_name: str = "",
                    document_source: str = "Passport") -> str:
    agent = _build_agent()
    return _invoke(agent, (
        f"Register client in the legal name register:\n"
        f"client_id      : {client_id}\n"
        f"legal_full_name: {legal_full_name}\n"
        f"first_name     : {first_name}\n"
        f"middle_name    : {middle_name}\n"
        f"last_name      : {last_name}\n"
        f"document_source: {document_source}"
    ))


def verify_document(document_type: str, client_id: str, name_in_document: str) -> str:
    agent = _build_agent()
    return _invoke(agent, (
        f"Verify the name on a '{document_type}' document before finalisation.\n"
        f"client_id       : {client_id}\n"
        f"name_in_document: {name_in_document}\n\n"
        f"Use verify_document_name. If blocked, confirm Peter has been notified."
    ))


def resolve_discrepancy(check_id: str, resolved_by: str, confirmed_legal_name: str) -> str:
    agent = _build_agent()
    return _invoke(agent, (
        f"Resolve name discrepancy check_id={check_id}.\n"
        f"Resolved by          : {resolved_by}\n"
        f"Confirmed legal name : {confirmed_legal_name}"
    ))
