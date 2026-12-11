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
- **Deployed on AWS with Terraform:** EC2, private S3, least-privilege IAM role, budget alerts and idle auto-stop ([details](#deploy-on-aws-terraform)).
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
| Cloud | AWS (EC2, S3, IAM, Systems Manager, CloudWatch, Budgets) |
| Infrastructure as Code | Terraform |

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

## Deploy on AWS (Terraform)

The `infra/` folder deploys the same app to AWS with **Infrastructure as Code**. One command creates
everything, and one command deletes it.

```mermaid
flowchart LR
    U[User browser] -->|port 8501 only<br/>Security Group| E[EC2 m7i-flex.large<br/>Ubuntu 24.04<br/>Ollama + ChromaDB + Streamlit]
    E -->|IAM role:<br/>read-only, one bucket| S[(S3 bucket<br/>private, encrypted<br/>company documents)]
    C[CloudWatch alarm] -->|CPU under 3% for 2 h| X[Auto-stop EC2]
    B[AWS Budget] -->|50% / 100% alerts| M[Email]
```

| AWS service | What it does here | Why |
|---|---|---|
| **EC2** | One server runs the models, the vector database and the web app | Simple, and the models stay inside the company's own cloud account |
| **S3** | Stores the documents in a private bucket, with public access blocked | Documents are managed separately from the code |
| **IAM role** | The server reads the bucket with a role, never with access keys | Least privilege: read-only, one bucket, no secrets on disk |
| **Security Group** | Only the app port (8501) is open; there is no SSH port | Smallest possible attack surface |
| **Systems Manager** | Admin shell access from the AWS console instead of SSH | No keys to lose, every session is logged |
| **CloudWatch** | Stops the server automatically after 2 idle hours | Cost control for a demo that isn't used all day |
| **AWS Budgets** | Emails at 50% and 100% of a monthly limit | Cost safety, created before anything else |

```bash
cd infra
# Create terraform.tfvars with:  alert_email = "you@example.com"
terraform init
terraform plan      # preview, changes nothing
terraform apply     # about 1 minute, then ~10 minutes for the server to download the models
terraform destroy   # delete everything and stop all costs
```

The server has no GPU, so it runs the smaller **Qwen 2.5 3B** model (set with `NAJM_LLM_MODEL`).
Tested on the live deployment: the employee salary refusal, the manager salary answer, and the Gulf-dialect
meal-allowance question all answer correctly, in about 15 seconds each on CPU (the first question after a start
takes longer while the models load into memory).

**Lesson learned:** the first boot failed because EC2 user data runs without a `HOME` folder, which the
Ollama command needs. The fix was one line in `setup.sh`; Terraform then replaced only the server and
left the bucket, role and budget untouched.
For a real Saudi company, the region would be chosen for data residency (a region in the Kingdom or the GCC),
and a GPU instance or a managed model service would replace the CPU model.

## Project structure

```
├── documents/
│   ├── everyone/        # visible to all employees (leave, travel, IT, product FAQ...)
│   └── managers/        # confidential: salaries, hiring plan, performance reviews
├── ingest.py            # split documents into chunks and store them in ChromaDB
├── rag.py               # search with permission filter + generate the answer
├── app.py               # Streamlit chat interface
├── evaluate.py          # 30-question evaluation suite
├── results.md           # latest evaluation report
└── infra/               # AWS deployment (Terraform)
    ├── main.tf          # budget, S3, IAM role, security group, EC2, auto-stop alarm
    ├── variables.tf     # region, server size, model, allowed IPs
    ├── outputs.tf       # app URL, start/stop commands
    └── setup.sh         # first-boot script: installs Ollama, the app, and the index
```

## Next steps

- [ ] Compare models on the same test set (Qwen 2.5 7B vs 14B vs ALLaM, a Saudi Arabic model)
- [ ] Ignore weakly related chunks with a similarity threshold
- [ ] Conversation memory for follow-up questions
- [ ] PDF and Word document support
- [ ] Real login instead of a role picker
- [ ] 👍/👎 feedback on answers, feeding wrong answers back into the test set
