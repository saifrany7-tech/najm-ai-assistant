"""
STEP 3: THE USER INTERFACE (a chat web page)

Streamlit turns a Python script into a web page. Every time the user does
something (types a message, changes a menu), Streamlit runs this whole file
again from top to bottom. That's why we keep the chat history in
"st.session_state": it survives between those re-runs.

Run it with:  streamlit run app.py
"""

import streamlit as st

from ingest import DATABASE_FOLDER, build_index
from rag import ask, detect_language

st.set_page_config(page_title="Najm Tech Assistant", page_icon="⭐", initial_sidebar_state="expanded")

# --- First run: build the search database if it doesn't exist yet ---
if not DATABASE_FOLDER.exists():
    with st.spinner("Preparing the company documents for the first time..."):
        build_index()

# --- Sidebar: choose a role (this is how we demo permissions) ---
with st.sidebar:
    st.header("Who are you?")
    role_label = st.radio("Role", ["Employee", "Manager"])
    role = role_label.lower()

    if role == "manager":
        st.info("You can see ALL documents, including confidential ones.")
    else:
        st.info("You can see general company documents only.")

    st.divider()
    st.caption("Try asking:")
    st.caption("- How many annual leave days do I get?")
    st.caption("- What is the hotel limit abroad?")
    st.caption("- What is the salary range for a Team Lead?")
    st.caption("- Who won the World Cup? (not in documents)")

    if st.button("Clear chat"):
        st.session_state.messages = []

# --- Main area ---
st.title("⭐ Najm Tech Assistant")
st.caption("Ask me about company policies. I answer only from company documents.")

# The chat history: a list of {"role": "user"/"assistant", "content": "...", "chunks": [...]}
if "messages" not in st.session_state:
    st.session_state.messages = []


def show_text(text: str) -> None:
    """Show a message. Arabic is written right-to-left, so we align it to the right."""
    if detect_language(text) == "Arabic":
        st.markdown(f'<div dir="rtl" style="text-align: right">\n\n{text}\n\n</div>', unsafe_allow_html=True)
    else:
        st.markdown(text)


def show_sources(chunks: list[dict]) -> None:
    """Show which document pieces the answer was based on (transparency builds trust)."""
    with st.expander(f"Sources searched ({len(chunks)} pieces)"):
        for chunk in chunks:
            st.markdown(f"**{chunk['source']}** - distance {chunk['distance']}")
            st.text(chunk["text"])


# Draw the conversation so far
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        show_text(message["content"])
        if message.get("chunks"):
            show_sources(message["chunks"])

# Wait for a new question
question = st.chat_input("Type your question...")

if question:
    # Show the user's message
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        show_text(question)

    # Get and show the answer
    with st.chat_message("assistant"):
        with st.spinner("Searching documents and thinking..."):
            result = ask(question, role)

        if result["error"]:
            text = f"⚠️ {result['error']}"
        else:
            text = result["answer"]

        show_text(text)
        show_sources(result["chunks"])

    st.session_state.messages.append(
        {"role": "assistant", "content": text, "chunks": result["chunks"]}
    )
