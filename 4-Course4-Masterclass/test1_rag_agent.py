# =============================================================================
# COURSE 4 — TEST 1: RAG AGENT (RETRIEVAL-AUGMENTED GENERATION)
# =============================================================================
# WHAT THIS DOES:
#   Loads real documents into a searchable index (vector store).
#   An agent can then answer questions about those documents accurately —
#   by retrieving the relevant text passages and using them as context.
#
#   The key difference from a regular LLM:
#   A regular LLM answers from its training data (general knowledge, may hallucinate).
#   A RAG agent answers from YOUR specific documents (grounded in your content).
#
# HOW RAG WORKS (simplified):
#   1. Documents → split into small chunks → convert each chunk to a number vector
#      (this is called "embedding")
#   2. All vectors stored in a searchable database (FAISS vector store)
#   3. When a question arrives → convert it to a vector → find the closest chunks
#   4. Pass those chunks + question to the LLM → LLM answers using the chunks
#
# TWO PHASES:
#   Phase 1: BUILD INDEX  — run this ONCE before the demo with the instructor's docs
#   Phase 2: QUERY AGENT  — run this during the demo to answer questions
#
# HOW TO RUN:
#   Step 1 (before demo): Set BUILD_INDEX = True, put your document paths in DOCUMENTS
#   Step 2 (during demo): Set BUILD_INDEX = False, the index loads from disk
#
# ON DEMO DAY:
#   Instructor gives you 3 documents the night before.
#   Run Phase 1 to build the index from those documents.
#   Come to the demo with Phase 2 ready — the agent loads instantly from the saved index.
# =============================================================================

import os
from dotenv import load_dotenv
from langchain_community.document_loaders import TextLoader, PyPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain.tools.retriever import create_retriever_tool
from langchain_core.messages import HumanMessage
from langgraph.prebuilt import create_react_agent

load_dotenv()


# =============================================================================
# CONFIGURATION — CHANGE THESE BEFORE RUNNING
# =============================================================================

# Set to True the FIRST time to build and save the index from your documents.
# Set to False after that — the index loads from disk and this saves time + money.
BUILD_INDEX = True

# Paths to the documents you want to load.
# Replace these with the paths to the instructor's actual documents on demo day.
DOCUMENTS = [
    "../shared/sample_docs/sample_nda.txt",
    "../shared/sample_docs/sample_contract.txt",
    "../shared/sample_docs/sample_invoice.txt"
]

# Where to save / load the index from disk
INDEX_PATH = "./rag_index"


# =============================================================================
# PHASE 1 — BUILD THE VECTOR STORE (run once)
# =============================================================================

def build_index(document_paths: list[str]) -> FAISS:
    """
    Loads documents, splits them into chunks, embeds them, and saves the index.

    Why chunks?
    LLMs have a context limit — you can't feed in an entire document.
    By splitting into chunks (e.g. 500 words each), we can search for
    just the relevant parts rather than sending everything.

    Why embeddings?
    An embedding converts text into a list of numbers (a vector) that
    captures the semantic meaning. Two sentences with similar meaning
    get similar vectors — so we can search by meaning, not just keywords.
    """
    print(f"Loading {len(document_paths)} documents...")
    all_docs = []

    for path in document_paths:
        print(f"  Loading: {path}")
        if path.endswith(".pdf"):
            # PyPDFLoader for PDF files
            loader = PyPDFLoader(path)
        else:
            # TextLoader for .txt files
            loader = TextLoader(path, encoding="utf-8")
        all_docs.extend(loader.load())

    print(f"Loaded {len(all_docs)} document pages/sections.")

    # Split into chunks
    # chunk_size=500: each chunk is up to 500 characters
    # chunk_overlap=50: 50 characters of overlap between chunks so context isn't cut abruptly
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50
    )
    chunks = splitter.split_documents(all_docs)
    print(f"Split into {len(chunks)} chunks.")

    # Embed each chunk using OpenAI's embedding model
    # text-embedding-3-small is fast and cheap — good for demos
    print("Embedding chunks (this calls the OpenAI API)...")
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")

    # Build the FAISS vector store from the chunks and their embeddings
    vectorstore = FAISS.from_documents(chunks, embeddings)

    # Save to disk so we don't have to rebuild every time
    vectorstore.save_local(INDEX_PATH)
    print(f"Index saved to {INDEX_PATH}/")

    return vectorstore


# =============================================================================
# PHASE 2 — LOAD THE INDEX AND BUILD THE RAG AGENT
# =============================================================================

def load_index() -> FAISS:
    """
    Loads the previously saved vector store from disk.
    Much faster than rebuilding — use this during the demo.
    """
    print(f"Loading index from {INDEX_PATH}/...")
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    vectorstore = FAISS.load_local(
        INDEX_PATH,
        embeddings,
        allow_dangerous_deserialization=True  # required flag for loading FAISS from disk
    )
    print("Index loaded successfully.")
    return vectorstore


def build_rag_agent(vectorstore: FAISS):
    """
    Wraps the vector store in a retriever tool and gives it to a ReAct agent.

    What is a retriever tool?
    It is a function the agent can call to search the vector store.
    When the agent needs to answer a question, it decides whether to call
    this tool. If it does, it gets back the most relevant document chunks.

    What is a ReAct agent?
    ReAct = Reason + Act. The agent reasons about what to do, calls tools,
    observes the results, and repeats until it has enough to answer.
    """
    # Turn the vector store into a retriever (returns top 4 most relevant chunks)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 4})

    # Wrap the retriever in a LangChain tool so the agent can call it
    retriever_tool = create_retriever_tool(
        retriever,
        name="search_documents",
        description=(
            "Search the loaded legal documents to find specific information. "
            "Use this tool whenever you need to answer a question about the documents. "
            "Input should be a natural language query about the documents."
        )
    )

    # The LLM that will reason and answer
    llm = ChatOpenAI(model="gpt-4o", temperature=0)

    # create_react_agent builds a LangGraph agent with the tool automatically wired in
    agent = create_react_agent(llm, tools=[retriever_tool])
    return agent


def ask_question(agent, question: str) -> str:
    """
    Asks the RAG agent a question and returns the answer.
    The agent will automatically use the retriever tool to search the documents.
    """
    result = agent.invoke({
        "messages": [HumanMessage(content=question)]
    })
    # The last message in the result is the agent's final answer
    return result["messages"][-1].content


# =============================================================================
# MAIN — ENTRY POINT
# =============================================================================

if __name__ == "__main__":

    # ── PHASE 1: BUILD OR LOAD THE INDEX ──────────────────────────────────
    if BUILD_INDEX:
        print("\n" + "="*60)
        print("PHASE 1: BUILDING INDEX FROM DOCUMENTS")
        print("="*60)
        vectorstore = build_index(DOCUMENTS)
    else:
        print("\n" + "="*60)
        print("PHASE 1: LOADING EXISTING INDEX FROM DISK")
        print("="*60)
        vectorstore = load_index()

    # ── PHASE 2: BUILD THE AGENT ───────────────────────────────────────────
    print("\n" + "="*60)
    print("PHASE 2: RAG AGENT READY")
    print("Ask questions about the loaded documents.")
    print("Type 'quit' to exit.")
    print("="*60)

    agent = build_rag_agent(vectorstore)

    # ── INTERACTIVE Q&A LOOP ───────────────────────────────────────────────
    # The instructor will ask questions live — the agent retrieves from documents
    while True:
        print()
        question = input("Your question: ").strip()

        if question.lower() in ["quit", "exit", "q"]:
            print("Exiting.")
            break

        if not question:
            continue

        print("\nSearching documents and generating answer...")
        answer = ask_question(agent, question)
        print(f"\nAnswer:\n{answer}")
        print("\n" + "─"*50)
