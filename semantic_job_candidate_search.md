# AI-Powered Semantic Job & Candidate Search

## 1. Project Overview

Build a learning-focused application that uses **embeddings and semantic
search** to find relevant candidates for jobs---and relevant jobs for
candidates.

Unlike keyword-based search, the system should understand the meaning of
a search query and match it with information in resumes and job
descriptions, even when different wording is used.

**Primary learning objective:** understand how text is converted into
embeddings, stored as vectors, and retrieved through semantic
similarity.

## 2. Problem to Solve

Keyword search can miss relevant candidates when their resumes use
different terms from a recruiter's query.

For example:

  Recruiter searches for    Resume contains
  ------------------------- -------------------------------------
  REST API development      Django REST Framework
  AWS deployment            Applications deployed on Amazon EC2
  Database optimization     PostgreSQL query tuning
  Asynchronous processing   Background tasks using Celery

The application should retrieve relevant profiles based on meaning, not
just exact word matches.

## 3. Core Features

### A. Resume ingestion

1.  Upload a resume.
2.  Use an LLM to extract relevant information into a consistent,
    structured format.
3.  Split the extracted information into meaningful items, such as
    skills, responsibilities, experience, qualifications, tools and
    domain knowledge.
4.  Generate an embedding for each item.
5.  Store the extracted text and vectors in PostgreSQL with pgvector.

The original resume file does not need to be retained in the first
version.

### B. Job description ingestion

1.  Submit a job description.
2.  Use an LLM to extract its requirements into the same general
    categories.
3.  Generate embeddings for each requirement.
4.  Store the requirements and vectors.

The extraction format should be flexible enough to support different
professions and industries---not only software development.

### C. Natural-language candidate search

A recruiter can enter a query such as:

> Find candidates who can build scalable backend systems and have
> experience with Python, databases and cloud deployment.

The system should:

1.  Generate an embedding for the query.
2.  Search candidate evidence using vector similarity.
3.  Retrieve the most relevant evidence.
4.  Group results by candidate.
5.  Display ranked candidates with the evidence that matched.

### D. Reverse job search

Allow a candidate profile to be searched against stored job requirements
to find relevant opportunities.

### E. Evidence-based evaluation

Optionally pass retrieved evidence to an LLM to assess how well it
supports each job requirement.

Return: - Relevant matching evidence - Requirements with no supporting
evidence - An explanation of the assessment - An overall evaluation
score, clearly distinguished from raw vector similarity

## 4. How Semantic Search Works

1.  Convert resume items, job requirements and user queries into
    embeddings.
2.  Store the vectors alongside their original text and metadata.
3.  Convert a search query into an embedding using the same embedding
    model.
4.  Compare the query vector with stored vectors using cosine similarity
    or vector distance.
5.  Retrieve the most relevant results.

**Example**

Query: "Build scalable backend systems"

Possible matching resume evidence: - "Designed high-traffic Django REST
APIs." - "Built distributed services using Python and Redis." -
"Optimized database queries for a web platform."

These may be relevant even though they do not use the exact search
phrase.

## 5. High-Level Architecture

``` text
                  FastAPI Backend
                         |
          +--------------+--------------+
          |                             |
    Resume Ingestion              Job Ingestion
          |                             |
     LLM Extraction                LLM Extraction
          |                             |
   Extracted Evidence             Extracted Requirements
          |                             |
          +--------------+--------------+
                         |
                Embedding Generation
                         |
               PostgreSQL + pgvector
                         |
                 Semantic Search
                         |
             Retrieval and Ranking
                         |
             Optional LLM Evaluation
                         |
                   Vue Frontend
```

## 6. Suggested Technology Stack

  Component               Technology
  ----------------------- ------------------------
  Backend API             Python, FastAPI
  Structured extraction   OpenAI API
  Embeddings              OpenAI embedding model
  Database                PostgreSQL
  Vector search           pgvector
  ORM and migrations      SQLAlchemy, Alembic
  Frontend                Vue 3
  Local environment       Docker Compose

## 7. Learning Milestones

  -----------------------------------------------------------------------
  Milestone               Implementation          Concepts learned
  ----------------------- ----------------------- -----------------------
  1\. Data extraction     Parse resumes and job   LLM extraction, schemas
                          descriptions into       
                          structured items        

  2\. Embeddings          Generate vectors for    Embeddings, dimensions,
                          each extracted item     vector representations

  3\. Vector storage      Store vectors in        pgvector, vector data
                          PostgreSQL              types

  4\. Semantic search     Search candidate        Cosine similarity,
                          evidence using natural  nearest-neighbor search
                          language                

  5\. Ranking             Group and rank evidence Retrieval, aggregation,
                          by candidate            relevance

  6\. Reverse search      Find jobs relevant to a Query embeddings,
                          candidate               reusable search

  7\. Evaluation          Use an LLM to assess    Reranking, grounded
                          retrieved evidence      evaluation

  8\. Improvements        Add filters and hybrid  Metadata filtering,
                          search                  keyword + vector search
  -----------------------------------------------------------------------

## 8. Initial Scope

Keep the first version deliberately small:

-   Upload resumes and submit job descriptions.
-   Extract structured information using an LLM.
-   Generate and store embeddings for individual items.
-   Search candidates using natural-language queries.
-   Display similarity-ranked results with matching evidence.
-   Search relevant jobs using a candidate profile.

Do not initially build a full applicant-tracking system, recruiter
workflow, messaging system, or complex scoring engine.

## 9. Important Design Principles

-   **Use embeddings for retrieval:** semantic similarity helps find
    relevant evidence; it does not prove that a candidate meets a
    requirement.
-   **Use LLMs for extraction and reasoning:** let the LLM structure
    documents and optionally evaluate retrieved evidence.
-   **Keep original text:** every vector must be linked to the text it
    represents so results are explainable.
-   **Use consistent categories:** categories help organize and
    optionally filter results, while semantic similarity does the
    matching.
-   **Avoid unsupported claims:** a missing resume detail means there is
    no evidence in the submitted profile, not necessarily that the
    candidate lacks the ability.
-   **Evaluate search quality:** test results against manually reviewed
    examples rather than treating similarity scores as qualification
    percentages.

## 10. Project Success Criteria

The first version is successful when:

1.  Resume and job-description content can be extracted into a
    consistent structure.
2.  Each extracted item can be embedded and stored.
3.  Natural-language queries retrieve relevant evidence without relying
    on exact keyword matches.
4.  Results show which resume evidence caused a candidate to appear.
5.  Search relevance can be tested and improved using example queries
    and manually reviewed results.

## 11. Current Status

The first version of this plan is now in the repository. Search runs
on evidence items, not on one vector for a whole resume or job.

### In the repo

-   `resume_items` and `job_requirements` store category, original text,
    and a 1536-dimension embedding. Parent `candidates`, `resumes`, and
    `jobs` rows remain.
-   `resumes.file_path` is optional. Upload keeps the original filename
    only. The file itself is not saved.
-   `resumes.embedding` and `jobs.embedding` are still in the schema and
    are left unused.
-   `POST /resumes` reads a PDF or DOCX, extracts items with the chat
    model, embeds each item, and stores them.
-   `POST /jobs` does the same for a job description.
-   `POST /search/candidates` embeds the query, searches resume items,
    and groups the closest evidence by candidate.
-   `POST /search/jobs` embeds a candidate's evidence and searches job
    requirements.
-   `POST /evaluate` compares one candidate with one job and returns an
    evidence score that is separate from similarity.
-   The Vue page covers upload, job submit, both searches, and
    evaluation.
-   `pypdf` and `python-docx` are listed in `requirements.txt`.

### What you run before using it

1.  Start Postgres with `docker compose up -d`.
2.  Copy `backend/.env.example` to `backend/.env` and set
    `OPENAI_API_KEY`.
3.  Install the new Python packages, then run `alembic upgrade head`
    from `backend`.
4.  Start the API and the Vue app, then open `http://localhost:5173`.

### What to expect

-   The first upload or job submit calls OpenAI twice: once to extract
    items, once to embed them. It is slower than a plain save, and it
    spends API credit.
-   Search returns people or jobs with the lines that were close to the
    query. Different wording can still match. The percentage is vector
    similarity, not a hiring score.
-   An empty database returns no matches. A missing API key returns a
    clear error instead of storing anything.
-   Evaluate is optional. Use it after at least one resume and one job
    exist. Its 0–100 score is the model's reading of the evidence.

------------------------------------------------------------------------

**Project goal:** Build a practical semantic search engine for jobs and
candidates, using embeddings as the foundation for retrieval and LLMs
for structured extraction and evidence-based evaluation.
