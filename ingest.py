"""
STEP 1 OF RAG: INGEST (prepare the documents for searching)

What this file does:
  1. Reads every document in the "documents" folder.
  2. Splits each document into small pieces called "chunks".
  3. Stores the chunks in a vector database (ChromaDB) so we can search them by meaning.

Run it with:  python ingest.py
You only need to run it again when the documents change.
"""

from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import OllamaEmbeddingFunction

# Folder paths (Path makes this work on Windows, Mac and Linux)
PROJECT_FOLDER = Path(__file__).parent
DOCUMENTS_FOLDER = PROJECT_FOLDER / "documents"
DATABASE_FOLDER = PROJECT_FOLDER / "vector_db"

COLLECTION_NAME = "company_docs"  # like a "table" name inside the database

# The EMBEDDING MODEL turns text into a list of numbers that represents its MEANING.
# Texts with similar meaning get similar numbers, so "vacation days" can find a
# chunk about "annual leave" even though the words are different.
#
# We use "bge-m3" (free, runs on this PC through Ollama). It understands 100+ languages,
# so an ARABIC question can find the right ENGLISH document: "إجازة مرضية" ≈ "sick leave".
# (ChromaDB's built-in default model only understands English.)
EMBEDDING_FUNCTION = OllamaEmbeddingFunction(
    url="http://localhost:11434",  # where Ollama runs on this computer
    model_name="bge-m3",
)


def split_into_chunks(text: str) -> list[str]:
    """
    Split one document into chunks.

    WHY split at all?
      - Search works better on small, focused pieces than on whole documents.
      - We only send the most relevant pieces to the AI, which is cheaper and more accurate.

    HOW we split: at every "## " heading (a section in Markdown).
    Each chunk also gets the document title on top, so the chunk still makes
    sense on its own (e.g. "Leave Policy > Sick leave").
    """
    lines = text.strip().splitlines()
    title = lines[0].lstrip("# ").strip()  # first line is the "# Title"

    chunks = []
    current_section = []

    for line in lines[1:]:
        if line.startswith("## ") and current_section:
            # A new section starts -> save the previous one
            chunks.append(title + "\n" + "\n".join(current_section).strip())
            current_section = []
        current_section.append(line)

    if current_section:
        chunks.append(title + "\n" + "\n".join(current_section).strip())

    # Skip empty or almost-empty chunks
    return [chunk for chunk in chunks if len(chunk) > len(title) + 20]


def build_index() -> int:
    """Read all documents, chunk them, and save them in ChromaDB. Returns the number of chunks."""
    database = chromadb.PersistentClient(path=str(DATABASE_FOLDER))

    # Start fresh every time, so deleted or changed documents don't leave old chunks behind
    try:
        database.delete_collection(COLLECTION_NAME)
    except Exception:
        pass  # the collection didn't exist yet, that's fine

    # Create the collection and tell it which embedding model to use
    collection = database.create_collection(COLLECTION_NAME, embedding_function=EMBEDDING_FUNCTION)

    ids, texts, metadatas = [], [], []

    for file_path in sorted(DOCUMENTS_FOLDER.rglob("*.md")):
        # The folder name is the ACCESS LEVEL: "everyone" or "managers".
        # This is how we do permissions: each chunk remembers who may see it.
        access_level = file_path.parent.name
        text = file_path.read_text(encoding="utf-8")

        for number, chunk in enumerate(split_into_chunks(text)):
            ids.append(f"{file_path.stem}-{number}")
            texts.append(chunk)
            metadatas.append({"source": file_path.name, "access": access_level})

    # Adding the texts makes ChromaDB create the embeddings and store everything
    collection.add(ids=ids, documents=texts, metadatas=metadatas)
    return len(ids)


if __name__ == "__main__":
    count = build_index()
    print(f"Done! Stored {count} chunks in {DATABASE_FOLDER}")
