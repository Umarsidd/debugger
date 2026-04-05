# AI Code Reviewer and Bug Fixing System

An end-to-end FastAPI and Streamlit project that reviews code with LLMs, surfaces bugs, performance risks, and security issues, suggests fixes, scores code quality, and can automate GitHub pull request reviews.

## What it includes

- FastAPI backend for snippet and file review
- Streamlit UI for local interactive use
- LangChain prompt pipeline for LLM-based explanations and repaired code
- OpenAI and Hugging Face provider support with a rule-based fallback
- Multi-language detection across common source file types
- Static analysis integration hooks for tools like `ruff`, `bandit`, `eslint`, and `semgrep`
- Code quality scoring and optimization suggestions
- GitHub PR review automation endpoint with optional summary comment posting

## Project structure

```text
backend/
  app/
    config.py
    main.py
    models.py
    services/
      github_integration.py
      language_support.py
      providers.py
      reviewer.py
      scoring.py
      static_analysis.py
frontend/
  streamlit_app.py
requirements.txt
.env.example
```

## Run locally

1. Create a virtual environment and install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and add at least one provider key:

   ```powershell
   Copy-Item .env.example .env
   ```

3. Start the API:

   ```powershell
   uvicorn backend.app.main:app --reload
   ```

4. Start the UI in a second terminal:

   ```powershell
   $env:DEBUGGER_BACKEND_URL = "http://127.0.0.1:8000"
   streamlit run frontend/streamlit_app.py
   ```

## API endpoints

- `GET /health`
- `GET /languages`
- `POST /review`
- `POST /github/review-pr`

### Review request examples

Snippet review:

```powershell
curl -X POST http://localhost:8000/review `
  -F "code=def greet(names=[]): return names" `
  -F "filename=example.py" `
  -F "provider=openai"
```

Uploaded file review:

```powershell
curl -X POST http://localhost:8000/review `
  -F "file=@app.py" `
  -F "provider=huggingface"
```

Pull request review:

```powershell
curl -X POST http://localhost:8000/github/review-pr `
  -H "Content-Type: application/json" `
  -d "{\"owner\":\"Umarsidd\",\"repo\":\"debugger\",\"pr_number\":1,\"github_token\":\"<token>\",\"provider\":\"openai\",\"post_review_comment\":false}"
```

## Static analysis notes

The backend automatically attempts to run language-appropriate tools when they are installed on the host machine.

- Python: `ruff`, `bandit`, `semgrep`
- JavaScript/TypeScript: `eslint`, `semgrep`
- Go/Java/PHP/Ruby/Rust/Shell: `semgrep`

`ruff` and `bandit` are included in `requirements.txt` for Python projects. If any tool is missing, the API reports it in `unavailable_tools` without failing the review.

## GitHub integration notes

The PR automation endpoint currently reviews changed file patches returned by the GitHub Pull Request Files API. That keeps the implementation simple and makes it easy to post a summarized comment back to the PR.

For richer automation, the next step would be inline review comments on exact diff hunks plus repository cloning for full-file context.
