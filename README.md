# Grounded Answer RAG System — Calder County Policy Manual

Grounded Q&A assistant over the **Calder County Social Services Policy Manual** and **Amendment No. 2026-01**. Every answer cites the exact policy clause (`§x.y.z`) it relied on, along with cosine similarity scores. The system refuses to answer rather than guess when the manual doesn't settle the question or contains unresolved contradictions.

---

## Temporal Policy Rules (With Date vs. Without Date)

The system supports **temporal versioning** around the key policy boundary date: **1 March 2026** (effective date of Amendment No. 2026-01).

1. **Running WITH a Claim Date**:
   - **Pre-1 March 2026 (e.g., `2026-01-15`)**: Applies original base manual rules (e.g., $120/month earnings disregard under §6.4.1(a)). Triggers `REFUSE_CONTRADICTION` if pre-amendment clauses conflict (e.g., §4.3.2 10 days vs §9.1.4 30 days).
   - **Post-1 March 2026 (e.g., `2026-04-01`)**: Applies active Amendment No. 2026-01 provisions overlaying the base manual (e.g., $175/month earnings disregard under §1.1; unified 14-day reporting deadline under §2).

2. **Running WITHOUT a Claim Date (Unspecified Date)**:
   - When no date is provided and no date is detected in the query text, the system **never silently guesses** or defaults to today's date.
  - For date-sensitive questions, it refuses as ambiguous and asks the user/caseworker to provide the claim or change date.

---

## Requirements

- Python 3.10 or newer
- No third-party packages are required
- No vector database is required; retrieval is an in-memory clause-aware TF-IDF index
- No API key is required for the deterministic CLI
- Optional `GEMINI_API_KEY` may be placed in a local `.env` or environment, but it is not used as the evidence authority

## Installation

```powershell
git clone <repository-url>
cd Cloud_Brite_Grounded_RAG
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy `.env.example` to `.env` only if an optional API integration is being tested. Never commit `.env`.

## Ingestion and Running

There is no separate database build step. The CLI parses both files in `corpus/` at startup and preserves clause metadata.

```powershell
python src/main.py
python src/main.py "What is the monthly earnings disregard?" --date 2026-04-01
```

Use `--verbose` to display indexing details. A claim date can also be included in the question.

### 1. Run WITH a Specific Claim Date

#### Option A: Using the `--date` CLI flag (Recommended)
```bash
# Post-amendment policy (1 March 2026 onwards)
python src/main.py "What is the monthly earnings disregard?" --date 2026-04-01

# Pre-amendment policy (prior to 1 March 2026)
python src/main.py "What is the monthly earnings disregard?" --date 2026-01-15
```

#### Option B: Trailing positional date argument
```bash
python src/main.py "What is the monthly earnings disregard?" 2026-04-01
```

#### Option C: Natural language query containing the date
```bash
python src/main.py "What is the monthly earnings disregard for a claim on April 1 2026?"
python src/main.py "What is the monthly earnings disregard for January 2026?"
```

#### Sample Output (WITH Date `2026-04-01`):
```text
===========================================================================
QUERY: What is the monthly earnings disregard?
APPLICABLE CLAIM DATE: 2026-04-01
===========================================================================

For determinations made on or after 1 March 2026 (Claim Date: 2026-04-01), the Department disregards the first $175 per month of household earnings from employment [§6.4.1(a) as amended by Amendment No. 2026-01 §1.1].

---------------------------------------------------------------------------
EXPLICIT CLAUSE CITATIONS & COSINE SIMILARITY SCORES:
  • §6.4.2    | Cosine Similarity Score: 0.2572
  • §6.4.1    | Cosine Similarity Score: 0.2159
===========================================================================
```

---

### 2. Run WITHOUT a Claim Date (Date-Sensitive Questions)

Omit the date flag and date text from the query:
```bash
python src/main.py "What is the monthly earnings disregard?"
```

#### Expected Output (WITHOUT Date / Unspecified):
```text
===========================================================================
QUERY: What is the monthly earnings disregard?
APPLICABLE CLAIM DATE: UNSPECIFIED
===========================================================================

[REFUSAL: Ambiguous Query / Missing Fact Details]

The question is date-sensitive. Please provide the claim, determination, or change date so the applicable policy version can be selected.

---------------------------------------------------------------------------
EXPLICIT CLAUSE CITATIONS & COSINE SIMILARITY SCORES:
  • §6.4.2    | Cosine Similarity Score: 0.2572
  • §6.4.1    | Cosine Similarity Score: 0.2159
===========================================================================
```

---

### 3. Run Interactively

Launch interactive mode without passing arguments:
```bash
python src/main.py
```
**Interactive Prompt Example:**
```text
Question > What is the monthly housing support allowance?
Claim Date (YYYY-MM-DD or Month YYYY e.g. 2026-02-01, press Enter if unknown) > 2026-04-01
```
*(Pressing `Enter` at the date prompt refuses date-sensitive determinations rather than guessing.)*

---

## Evaluation & Test Suite

### Run Automated Unit Tests
```bash
python -m unittest discover -s tests
```

### Run Ten-Question Evaluation Report
```bash
# Evaluate the first 20 benchmark queries, including the ten-question core set
python tests/test_evaluation.py --report

# Evaluate the complete benchmark dataset
python tests/test_evaluation.py --full
```

---

## Component Inspection Commands

- **Inspect Raw Manual Loader**:
  ```bash
  python src/loader.py
  ```
- **Inspect Clause Chunker (148 Clause Chunks)**:
  ```bash
  python src/chunker.py
  ```
- **Test Candidate Retriever Directly**:
  ```bash
  python src/retriever.py
  ```

---

## Repository Structure

```
├── corpus/
│   ├── policy-manual.md         # Calder County Policy Manual (Base Policy as at 31 Dec 2025)
│   └── Amendment No. 2026-01.md # Amendment No. 2026-01 (Effective 1 March 2026)
├── src/
│   ├── __init__.py
│   ├── loader.py                # Policy manual text loader
│   ├── chunker.py               # §x.y.z clause chunker (148 chunks)
│   ├── retriever.py             # TF-IDF candidate retriever & date extractor
│   ├── verifier.py              # Clause verifier, contradiction & gap detector
│   ├── generator.py             # Grounded answer generator & refusal handler
│   ├── citation_validator.py     # Corpus/evidence citation validation
│   ├── llm_client.py            # LLM client integration
│   └── main.py                  # CLI entrypoint for querying the system
├── tests/
│   ├── __init__.py
│   ├── benchmark.json           # Benchmark test dataset
│   ├── evaluation_benchmark.md  # Evaluation benchmark documentation
│   ├── test_chunker.py          # Chunker unit tests
│   ├── test_evaluation.py       # Benchmark evaluation runner
│   ├── test_generator.py        # Generator unit tests
│   ├── test_loader.py           # Loader unit tests
│   ├── test_retriever.py        # Retriever unit tests
│   └── test_verifier.py         # Verifier unit tests
├── DECISIONS.md                 # Architectural & design decisions log
├── AI-USAGE.md                  # Log of AI assistance & prompt history
├── requirements.txt             # Dependencies
└── README.md                    # System documentation and evaluation guide
```
