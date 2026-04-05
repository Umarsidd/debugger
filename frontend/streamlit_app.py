from __future__ import annotations

import json
import os

import requests
import streamlit as st


BACKEND_URL = os.getenv("DEBUGGER_BACKEND_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="AI Code Reviewer", layout="wide")
st.title("AI Code Reviewer and Bug Fixing System")
st.caption("Review snippets, upload files, score code quality, and inspect suggested fixes.")

backend_url = st.sidebar.text_input("FastAPI backend URL", BACKEND_URL)
provider = st.sidebar.selectbox("LLM provider", ["openai", "huggingface", "fallback"])
mode = st.sidebar.radio("Input mode", ["Snippet", "File upload"])

code = ""
filename = ""
language = st.text_input("Language override (optional)")

if mode == "Snippet":
    filename = st.text_input("Filename (optional)", placeholder="app.py")
    code = st.text_area("Paste code", height=300, placeholder="Paste code here...")
else:
    uploaded_file = st.file_uploader("Upload a source file")

review_button = st.button("Analyze Code", type="primary", use_container_width=True)

if review_button:
    if mode == "Snippet" and not code.strip():
        st.error("Paste some code before starting the review.")
    elif mode == "File upload" and uploaded_file is None:
        st.error("Choose a file before starting the review.")
    else:
        with st.spinner("Analyzing code..."):
            files = {}
            data = {"language": language, "filename": filename, "provider": provider}
            if mode == "Snippet":
                data["code"] = code
            else:
                files["file"] = (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type or "text/plain")

            try:
                response = requests.post(f"{backend_url}/review", data=data, files=files, timeout=180)
            except requests.RequestException as exc:
                response = None
                st.error(f"Could not reach the backend: {exc}")

        if response and response.ok:
            payload = response.json()
            result = payload["result"]
            st.subheader(f"Score: {result['score']}/100")
            st.write(result["summary"])

            col1, col2, col3 = st.columns(3)
            col1.metric("Issues", len(result["issues"]))
            col2.metric("Static findings", len(result["static_analysis_findings"]))
            col3.metric("Provider", result["provider_used"])

            with st.expander("Score breakdown", expanded=True):
                for item in result["score_breakdown"]:
                    st.write(f"- {item}")

            with st.expander("Issues", expanded=True):
                if result["issues"]:
                    for issue in result["issues"]:
                        st.markdown(
                            f"**{issue['title']}**  \n"
                            f"Category: `{issue['category']}` | Severity: `{issue['severity']}` | Line: `{issue.get('line')}`"
                        )
                        st.write(issue["explanation"])
                        st.write(f"Recommendation: {issue['recommendation']}")
                else:
                    st.write("No issues were reported.")

            with st.expander("Static analysis findings"):
                if result["static_analysis_findings"]:
                    st.json(result["static_analysis_findings"])
                else:
                    st.write("No static analysis findings were returned.")

            with st.expander("Optimization suggestions", expanded=True):
                for suggestion in result["optimization_suggestions"]:
                    st.write(f"- {suggestion}")

            st.subheader("Fixed Code")
            st.code(result["fixed_code"], language=result["language"])

            st.subheader("Raw JSON")
            st.code(json.dumps(payload, indent=2), language="json")
        elif response is not None:
            st.error(f"Backend error: {response.text}")

st.divider()
st.subheader("GitHub PR Review Automation")

with st.form("github-review"):
    owner = st.text_input("Owner")
    repo = st.text_input("Repository")
    pr_number = st.number_input("PR number", min_value=1, step=1)
    github_token = st.text_input("GitHub token", type="password")
    post_comment = st.checkbox("Post summary comment back to GitHub")
    submit_pr_review = st.form_submit_button("Review Pull Request")

if submit_pr_review:
    request_payload = {
        "owner": owner,
        "repo": repo,
        "pr_number": int(pr_number),
        "github_token": github_token,
        "provider": provider,
        "post_review_comment": post_comment,
    }
    try:
        response = requests.post(f"{backend_url}/github/review-pr", json=request_payload, timeout=180)
    except requests.RequestException as exc:
        response = None
        st.error(f"Could not reach the backend: {exc}")

    if response and response.ok:
        st.success("Pull request reviewed successfully.")
        st.json(response.json())
    elif response is not None:
        st.error(f"PR review failed: {response.text}")
