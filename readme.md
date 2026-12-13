# AI Resume Matcher

This is a small hiring search tool. You load resumes and job descriptions, and it finds people or jobs by **meaning**, not by exact words.

A recruiter can search for “scalable backend systems” and still match a resume that says “built high-traffic Django REST APIs,” because those sentences mean similar things.

## The pieces

- **Vue page** (`frontend`) — the screen at `http://localhost:5173`. It talks to the API.
- **FastAPI** (`backend`) — the server on port 8000. It does the real work.
- **PostgreSQL + pgvector** (Docker) — the database. It stores text and number lists so similar meanings can be found quickly.
- **OpenAI** — reads documents and turns sentences into those number lists.

## What happens when you upload a resume

1. You send a PDF or DOCX, plus a name and email.
2. The API pulls the text out of the file. The file itself is not saved. Only the filename is kept.
3. A chat model splits the resume into short facts: skills, jobs, tools, education, and so on. It does not invent experience.
4. Each fact is turned into a list of 1,536 numbers (an embedding). Sentences with similar meaning get similar numbers.
5. Those facts and numbers go into `resume_items`. The person is stored in `candidates`. The same email means the same person.

A job description works the same way. The facts land in `job_requirements`.

## How search works

**Find candidates.** You type a sentence. That sentence becomes numbers, and the database looks for resume facts whose numbers are closest. A line under 40% similarity is hidden. Results are grouped by person, and the page keeps the top 5. The percentage on each line is how close the numbers are, not a hiring score.

Each of those people is then read by the chat model on their own. The calls run at the same time, up to 5 at once. The model sees only that person's lines and says whether they support the query, with a reason. One failed reading leaves the other people on the list. The reason is an evidence reading, not a hiring decision.

**Find jobs for a person.** The app glues that person’s resume facts into one text, turns it into numbers, and looks for the closest job requirements.

**Evaluate (optional).** You pick one person and one job. For each job requirement, it pulls the three closest resume lines, then asks the chat model whether that evidence actually supports the requirement. That returns a 0–100 score and an explanation. That score is the model’s reading of the evidence. It is separate from the similarity number used to find the lines.

## How the data is organized

```text
candidates  →  resumes  →  resume_items     (the searchable facts)
jobs        →  job_requirements             (the searchable requirements)
```

The whole-resume and whole-job embedding columns still exist, but the app does not use them. Search runs on the small facts, so you can see which line caused a match.

## Run it

1. Start Postgres:

   ```bash
   docker compose up -d
   ```

2. Copy `backend/.env.example` to `backend/.env` and set `OPENAI_API_KEY`.

3. From `backend`, install the Python packages, then apply the database migrations:

   ```bash
   pip install -r requirements.txt
   alembic upgrade head
   ```

4. Start the API from `backend`:

   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

5. Start the Vue app from `frontend`:

   ```bash
   npm install
   npm run dev
   ```

6. Open `http://localhost:5173`.

The first resume upload or job submit calls OpenAI twice: once to extract the facts, once to turn them into numbers. A candidate search calls OpenAI again: once to embed the query, then once per remaining person to read their lines. Those readings run together. An empty database, or a search whose closest lines are all under 40%, returns no matches. A missing API key returns an error instead of saving anything.
