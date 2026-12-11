# Najm Assistant: Private AI Assistant for Company Documents

An internal AI assistant that answers employee questions **only from company documents**,
cites its sources, respects **role-based permissions**, and works in **Arabic and English**.
It runs **fully on-premise** with open-source models: no API costs, and no company data
ever leaves the machine.

> Najm Tech is a fictional company. All documents in this repository are made up for this project.

| Employee view | Manager view |
|---|---|
| ![Employee view](screenshots/employee_view.webp) | ![Manager view](screenshots/manager_view.webp) |
| An employee asks about salaries and is refused: the confidential salary document is never even searched. | The same question from a manager returns the answer with its source. |

## Results

Evaluated on a 30-question test set (English, Arabic and Gulf dialect, manager-only questions,
permission checks, and questions with no answer in the documents):

| Metric | Result |
|---|---|
| **Answer accuracy** | **30/30 (100%)** |
| Retrieval accuracy (right document found) | 25/25 (100%) |
| Permission checks (employee asks for confidential data) | 3/3 refused |
| Hallucination checks (answer not in documents) | 2/2 said "not found" |
| Average response time | ~1 second (local GPU/CPU) |

Full per-question report: [results.md](results.md). Run it yourself with `python evaluate.py`.

## Features

- **RAG (Retrieval-Augmented Generation):** finds the relevant document sections, then the model answers only from them.
- **Source citations:** every answer names the document it came from, and the UI shows the exact passages used.
- **Role-based access control at the retrieval layer:** confidential chunks are filtered out *before* the model sees anything, so it cannot leak them, however the question is phrased.
- **Says "I don't know":** if the answer isn't in the documents, it says so instead of inventing one.
- **Arabic + English:** a multilingual embedding model lets an Arabic question find an English document. Answers come back in the language of the question.
- **Gulf dialect handling:** common dialect words are normalized to Modern Standard Arabic before the model sees the question.
- **Runs locally or in the cloud:** switch between a local open-source model (Ollama) and Claude (Anthropic API) with one setting.
- **Evaluation suite:** measures retrieval and answer accuracy separately, so failures can be traced to search or to the model.

## How it works

```mermaid
flowchart LR
    A[Company documents<br/>everyone/ + managers/] -->|ingest.py: split into chunks<br/>+ bge-m3 embeddings| B[(ChromaDB<br/>vector database)]
    Q[Employee question] --> N[Dialect normalization]
    N --> S{Search<br/>filtered by role}
    B --> S
    S -->|top 4 allowed chunks| P[Prompt:<br/>rules + chunks + question]
    P --> M[LLM<br/>Qwen 2.5 7B local<br/>or Claude]
    M --> R[Answer + sources]
```

1. **Ingest** (`ingest.py`): documents are split by section into chunks. Each chunk is turned into an embedding (numbers that represent its meaning) and stored with its source file and access level.
2. **Retrieve** (`rag.py`): the question is embedded with the same model, and the 4 most similar chunks *that the user's role may see* are retrieved.
3. **Generate** (`rag.py`): the chunks and the question are sent to the model with strict rules: answer only from the documents, cite sources, say "not found" otherwise.
4. **Interface** (`app.py`): a Streamlit chat page with a role picker and a "sources searched" panel.

## Design decisions and lessons learned

| Problem found | Cause | Fix |
|---|---|---|
| Arabic questions found the wrong documents | ChromaDB's default embedding model is English-only | Switched to **bge-m3**, a multilingual embedding model |
| English questions were answered in Arabic | Arabic examples in the system prompt confused the small model | The **code** detects the question's language and tells the model explicitly |
| "Meal allowance *outside* Saudi Arabia" returned the *inside* amount | The model misread the Gulf dialect word "برا" (outside); the same question in standard Arabic was correct | A small **dialect-to-standard** dictionary applied before the question reaches the model |
| Risk of confidential data leaking | Prompt rules alone can be bypassed | Permissions enforced in the **search filter**, not in the prompt |

Every fix was verified by re-running the full evaluation, to make sure it didn't break something else.

## Tech stack

| Part | Tool |
|---|---|
| Language | Python 3.12 |
| Vector database | ChromaDB |
| Embeddings | bge-m3 (multilingual, via Ollama) |
| LLM (local) | Qwen 2.5 7B (via Ollama) |
| LLM (cloud, optional) | Claude (Anthropic API) |
| UI | Streamlit |

## Run it

**Requirements:** Python 3.10+, [Ollama](https://ollama.com), about 6 GB of free disk space.

```bash
# 1. Download the models (one time)
ollama pull qwen2.5:7b
ollama pull bge-m3

# 2. Install the Python libraries
python -m venv .venv
.venv\Scripts\activate          # Windows  (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt

# 3. Build the search index, then start the app
python ingest.py
streamlit run app.py
```

Open http://localhost:8501, pick a role in the sidebar, and ask a question.

**Optional: use Claude instead of the local model.** Set `PROVIDER = "claude"` in `rag.py`
and set your API key in the terminal before starting the app: `ANTHROPIC_API_KEY=...`

## Project structure

```
├── documents/
│   ├── everyone/        # visible to all employees (leave, travel, IT, product FAQ...)
│   └── managers/        # confidential: salaries, hiring plan, performance reviews
├── ingest.py            # split documents into chunks and store them in ChromaDB
├── rag.py               # search with permission filter + generate the answer
├── app.py               # Streamlit chat interface
├── evaluate.py          # 30-question evaluation suite
└── results.md           # latest evaluation report
```

## Next steps

- [ ] Compare models on the same test set (Qwen 2.5 7B vs 14B vs ALLaM, a Saudi Arabic model)
- [ ] Ignore weakly related chunks with a similarity threshold
- [ ] Conversation memory for follow-up questions
- [ ] PDF and Word document support
- [ ] Real login instead of a role picker
- [ ] 👍/👎 feedback on answers, feeding wrong answers back into the test set
