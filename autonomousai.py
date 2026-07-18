import os
import ast
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_URL = "https://api.openai.com/v1/chat/completions"

class CodePayload(BaseModel):
    code: str

def local_ast_lint(code_str: str) -> str:
    try:
        tree = ast.parse(code_str)
        issues = []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                if len(node.body) > 50:
                    issues.append(f"Function '{node.name}' is too long (>50 lines).")
            if isinstance(node, ast.ExceptHandler):
                if node.type is None and len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    issues.append("Bare 'except: pass' detected. Handle exceptions properly.")
        return "\n".join(issues) if issues else "No structural linting anomalies found."
    except SyntaxError as e:
        return f"Syntax Error during local parsing: line {e.lineno}, col {e.offset} - {e.msg}"

@app.post("/api/review")
async def review_code(payload: CodePayload):
    if not payload.code.strip():
        raise HTTPException(status_code=400, detail="Code content cannot be empty.")
    
    lint_results = local_ast_lint(payload.code)
    
    if not OPENAI_API_KEY:
        return {
            "ast_analysis": lint_results,
            "ai_review": "AI Review skipped: OPENAI_API_KEY environment variable is not configured."
        }

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json"
    }
    
    prompt = f"Analyze this code for security vulnerabilities, logic bugs, and performance leaks. Categorize vulnerabilities based on OWASP Top 10. Format your output as clean, concise Markdown headers and bullet points.\n\nCode:\n```\n{payload.code}\n```"
    
    data = {
        "model": "gpt-4o-mini",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2
    }
    
    try:
        response = requests.post(OPENAI_URL, json=data, headers=headers, timeout=30)
        response.raise_for_status()
        ai_response = response.json()["choices"][0]["message"]["content"]
        return {
            "ast_analysis": lint_results,
            "ai_review": ai_response
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
