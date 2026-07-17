"""
MitraIDE — मित्र Python FastAPI Backend
=========================================
Full REST API backend that:
  • Serves the static frontend (index.html, app.js, style.css, models/)
  • Proxies Claude API calls (avoids browser CORS)
  • Manages an in-memory virtual file system (CRUD)
  • Simulates Git operations (status / add / commit / log)
  • Runs a local code-analysis heuristic when Claude is unavailable
  • Exposes a /api/status health-check endpoint

Run:
    uvicorn backend:app --reload --port 8000
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# ─── App Setup ─────────────────────────────────────────────────────────────────
app = FastAPI(
    title="MitraIDE Backend",
    description="Python backend for MitraIDE — मित्र AI coding assistant",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).parent

# Serve static files (CSS, JS, images, face-api models)
app.mount("/models", StaticFiles(directory=str(BASE_DIR / "models")), name="models")

# ─── In-Memory File System ──────────────────────────────────────────────────────
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


FS: Dict[str, Dict[str, Any]] = {
    "main.js": {
        "name": "main.js",
        "path": "main.js",
        "content": 'console.log("Hello, World!");',
        "language": "javascript",
        "created": _now(),
        "modified": _now(),
    },
    "index.html": {
        "name": "index.html",
        "path": "index.html",
        "content": "<!DOCTYPE html>\n<html>\n<head><title>Home</title></head>\n<body></body>\n</html>",
        "language": "html",
        "created": _now(),
        "modified": _now(),
    },
    "style.css": {
        "name": "style.css",
        "path": "style.css",
        "content": "body { font-family: sans-serif; }",
        "language": "css",
        "created": _now(),
        "modified": _now(),
    },
}

# ─── In-Memory Git State ────────────────────────────────────────────────────────
GIT_STATE: Dict[str, Any] = {
    "branch": "main",
    "unstaged": [],
    "staged": [],
    "history": [
        {
            "hash": "a1b2c3d",
            "message": "Initial commit: MitraIDE project setup",
            "author": "student@mitraide",
            "date": _now(),
            "files": [],
        }
    ],
}

# ─── Session Stats ──────────────────────────────────────────────────────────────
SESSION_STATS: Dict[str, Any] = {
    "start_time": _now(),
    "analysis_count": 0,
    "errors_fixed": 0,
    "lines_written": 0,
}

# ─── Pydantic Models ────────────────────────────────────────────────────────────


class FileCreate(BaseModel):
    name: str
    content: Optional[str] = ""
    path: Optional[str] = ""
    language: Optional[str] = None


class FileUpdate(BaseModel):
    content: str


class GitCommitRequest(BaseModel):
    message: str
    files: Optional[List[str]] = None  # None = commit all staged


class CodeAnalyzeRequest(BaseModel):
    code: str
    language: str
    emotion: Optional[str] = "neutral"
    same_code_runs: Optional[int] = 0


class GroqProxyRequest(BaseModel):
    model: Optional[str] = "llama-3.3-70b-versatile"
    max_tokens: Optional[int] = 1000
    messages: List[Dict[str, Any]]


# ─── Helper Utilities ───────────────────────────────────────────────────────────


def _short_hash() -> str:
    return hashlib.sha1(str(time.time()).encode()).hexdigest()[:7]


def _detect_language(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return {
        "js": "javascript", "ts": "typescript", "py": "python",
        "html": "html", "css": "css", "cpp": "cpp", "c": "c",
        "json": "json", "md": "markdown",
    }.get(ext, "text")


def _mark_file_modified(path: str) -> None:
    if path not in GIT_STATE["unstaged"] and path not in GIT_STATE["staged"]:
        GIT_STATE["unstaged"].append(path)


# ─── Routes: Root & Static ──────────────────────────────────────────────────────


@app.get("/", include_in_schema=False)
async def root():
    """Serve the MitraIDE frontend."""
    index_path = BASE_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    raise HTTPException(status_code=404, detail="index.html not found")


@app.get("/app.js", include_in_schema=False)
async def serve_appjs():
    path = BASE_DIR / "app.js"
    if path.exists():
        return FileResponse(str(path), media_type="application/javascript")
    raise HTTPException(status_code=404, detail="app.js not found")


@app.get("/style.css", include_in_schema=False)
async def serve_css():
    path = BASE_DIR / "style.css"
    if path.exists():
        return FileResponse(str(path), media_type="text/css")
    raise HTTPException(status_code=404, detail="style.css not found")


@app.get("/logo.png", include_in_schema=False)
async def serve_logo():
    path = BASE_DIR / "logo.png"
    if path.exists():
        return FileResponse(str(path), media_type="image/png")
    raise HTTPException(status_code=404, detail="logo.png not found")


# ─── Routes: API Status ─────────────────────────────────────────────────────────


@app.get("/api/status")
async def api_status():
    """Health-check endpoint."""
    return {
        "status": "online",
        "service": "MitraIDE Python Backend",
        "version": "1.0.0",
        "timestamp": _now(),
        "message": "MitraIDE — मित्र Backend is running normally.",
        "session": SESSION_STATS,
    }


# ─── Routes: Groq Proxy ────────────────────────────────────────────────────────


@app.post("/api/groq")
async def groq_proxy(body: GroqProxyRequest, request: Request):
    """
    Proxy endpoint for the Groq API (OpenAI-compatible).
    Reads the API key from the `x-api-key` header or GROQ_API_KEY env var.
    Groq endpoint: https://api.groq.com/openai/v1/chat/completions
    """
    api_key = (
        request.headers.get("x-api-key")
        or os.environ.get("GROQ_API_KEY", "")
    )
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail={
                "error": {
                    "message": (
                        "Groq API Key is missing. "
                        "Add your Groq key in Settings → AI Configuration. "
                        "Get a free key at console.groq.com"
                    )
                }
            },
        )

    payload = {
        "model": body.model,
        "max_tokens": body.max_tokens,
        "messages": body.messages,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
                json=payload,
            )
        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=502,
                detail={"error": {"message": f"Network error reaching Groq: {exc}"}},
            )

    if not resp.is_success:
        raise HTTPException(status_code=resp.status_code, detail=resp.json())

    SESSION_STATS["analysis_count"] += 1
    return resp.json()


# ─── Routes: Virtual File System ───────────────────────────────────────────────


@app.get("/api/files")
async def list_files():
    """Return all files in the virtual workspace."""
    return {
        "files": list(FS.values()),
        "count": len(FS),
    }


@app.get("/api/files/{file_path:path}")
async def get_file(file_path: str):
    """Return a single file's content."""
    if file_path not in FS:
        raise HTTPException(status_code=404, detail=f"File '{file_path}' not found")
    return FS[file_path]


@app.post("/api/files")
async def create_file(body: FileCreate):
    """Create a new file in the virtual workspace."""
    full_path = f"{body.path}/{body.name}" if body.path else body.name
    if full_path in FS:
        raise HTTPException(status_code=409, detail=f"File '{full_path}' already exists")

    FS[full_path] = {
        "name": body.name,
        "path": full_path,
        "content": body.content,
        "language": body.language or _detect_language(body.name),
        "created": _now(),
        "modified": _now(),
    }
    _mark_file_modified(full_path)
    return {"success": True, "file": FS[full_path]}


@app.put("/api/files/{file_path:path}")
async def update_file(file_path: str, body: FileUpdate):
    """Update the content of an existing file."""
    if file_path not in FS:
        raise HTTPException(status_code=404, detail=f"File '{file_path}' not found")

    FS[file_path]["content"] = body.content
    FS[file_path]["modified"] = _now()
    lines = body.content.count("\n") + 1
    SESSION_STATS["lines_written"] = max(SESSION_STATS["lines_written"], lines)
    _mark_file_modified(file_path)
    return {"success": True, "file": FS[file_path]}


@app.delete("/api/files/{file_path:path}")
async def delete_file(file_path: str):
    """Delete a file from the virtual workspace."""
    if file_path not in FS:
        raise HTTPException(status_code=404, detail=f"File '{file_path}' not found")

    deleted = FS.pop(file_path)
    # Remove from git tracking
    GIT_STATE["unstaged"] = [f for f in GIT_STATE["unstaged"] if f != file_path]
    GIT_STATE["staged"] = [f for f in GIT_STATE["staged"] if f != file_path]
    return {"success": True, "deleted": deleted["name"]}


# ─── Routes: Git Simulator ──────────────────────────────────────────────────────


@app.get("/api/git/status")
async def git_status():
    """Return the current git status."""
    return {
        "branch": GIT_STATE["branch"],
        "unstaged": GIT_STATE["unstaged"],
        "staged": GIT_STATE["staged"],
        "clean": len(GIT_STATE["unstaged"]) == 0 and len(GIT_STATE["staged"]) == 0,
    }


@app.get("/api/git/log")
async def git_log():
    """Return the full commit history."""
    return {
        "branch": GIT_STATE["branch"],
        "commits": GIT_STATE["history"],
        "total": len(GIT_STATE["history"]),
    }


@app.post("/api/git/add")
async def git_add(files: Optional[List[str]] = None):
    """Stage files (None or empty list stages everything)."""
    if not files:
        # Stage all unstaged files
        GIT_STATE["staged"] = list(set(GIT_STATE["staged"] + GIT_STATE["unstaged"]))
        GIT_STATE["unstaged"] = []
        return {"success": True, "staged": GIT_STATE["staged"]}

    for f in files:
        if f in GIT_STATE["unstaged"]:
            GIT_STATE["unstaged"].remove(f)
            if f not in GIT_STATE["staged"]:
                GIT_STATE["staged"].append(f)
    return {"success": True, "staged": GIT_STATE["staged"]}


@app.post("/api/git/commit")
async def git_commit(body: GitCommitRequest):
    """Create a commit from staged files."""
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Commit message cannot be empty")

    files_to_commit = body.files or GIT_STATE["staged"]
    if not files_to_commit:
        raise HTTPException(status_code=400, detail="Nothing to commit — no staged changes")

    commit = {
        "hash": _short_hash(),
        "message": body.message,
        "author": "student@mitraide",
        "date": _now(),
        "files": files_to_commit,
    }
    GIT_STATE["history"].insert(0, commit)

    # Clear staged/unstaged for committed files
    GIT_STATE["staged"] = [f for f in GIT_STATE["staged"] if f not in files_to_commit]
    GIT_STATE["unstaged"] = [f for f in GIT_STATE["unstaged"] if f not in files_to_commit]

    SESSION_STATS["errors_fixed"] += 1
    return {"success": True, "commit": commit}


# ─── Routes: Local Code Analyzer ───────────────────────────────────────────────


@app.post("/api/analyze")
async def analyze_code(body: CodeAnalyzeRequest):
    """
    Heuristic-based local code analysis (fallback when Claude is unavailable).
    Returns the same JSON shape as the Claude response.
    """
    code = body.code
    lang = body.language.lower()
    errors: List[Dict[str, Any]] = []

    # ── Universal checks ──
    if not code.strip():
        return {
            "hasErrors": False,
            "errors": [],
            "whatWentWell": "You opened the editor — that's step one!",
            "motivation": "Ready to code? Start with something small. Every program begins with a single line.",
            "nextStep": "Type `console.log('Hello!')` and click Run.",
            "moodBoost": True,
        }

    # ── Brace / bracket balance ──
    if lang in ("javascript", "css", "c", "cpp"):
        opens = code.count("{")
        closes = code.count("}")
        if opens != closes:
            errors.append({
                "line": None,
                "type": "syntax",
                "friendly": (
                    f"You have {opens} opening curly brace(s) but {closes} closing one(s). "
                    "Every {{ needs a matching }}!"
                ),
                "hint": "Count your braces — editors highlight matched pairs.",
                "severity": "critical",
            })

    # ── JavaScript-specific ──
    if lang == "javascript":
        # Missing semicolons (simple heuristic)
        lines = code.split("\n")
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if (
                stripped
                and not stripped.endswith((";", "{", "}", "//", ",", "(", "["))
                and not stripped.startswith(("//", "/*", "*", "if", "else", "for", "while", "function", "class", "return", "const", "let", "var", "import", "export"))
                and len(stripped) > 5
            ):
                pass  # Too noisy — skip for now

        # console.log without closing paren
        if re.search(r"console\.log\s*\([^)]*$", code, re.MULTILINE):
            errors.append({
                "line": None,
                "type": "syntax",
                "friendly": "A `console.log()` call might be missing its closing parenthesis `)`.",
                "hint": "Check every opening `(` has a matching `)`.",
                "severity": "critical",
            })

        # var usage warning
        if re.search(r"\bvar\b", code):
            errors.append({
                "line": None,
                "type": "best-practice",
                "friendly": "You used `var` — modern JavaScript prefers `const` or `let`.",
                "hint": "Use `const` when the value won't change, `let` when it will.",
                "severity": "suggestion",
            })

        # == instead of ===
        if re.search(r"[^=!<>]=[^=]", code.replace("=>", "")):
            pass  # tricky to do accurately — skip

    # ── Python-specific ──
    if lang == "python":
        # def without colon
        if re.search(r"def\s+\w+\s*\([^)]*\)\s*$", code, re.MULTILINE):
            errors.append({
                "line": None,
                "type": "syntax",
                "friendly": "A function definition is missing its colon `:` at the end.",
                "hint": "Python functions always end with a colon: `def my_function():`",
                "severity": "critical",
            })

        # print without parentheses (Python 2 style)
        if re.search(r"^\s*print\s+['\"]", code, re.MULTILINE):
            errors.append({
                "line": None,
                "type": "syntax",
                "friendly": "Looks like you used Python 2 `print` syntax. Python 3 needs parentheses.",
                "hint": "Change `print \"hello\"` to `print(\"hello\")`.",
                "severity": "critical",
            })

        # Indentation issues (tabs mixed with spaces)
        if "\t" in code and "    " in code:
            errors.append({
                "line": None,
                "type": "style",
                "friendly": "Your code mixes tabs and spaces for indentation.",
                "hint": "Pick one — Python recommends 4 spaces. Most editors can convert tabs to spaces.",
                "severity": "warning",
            })

    # ── C / C++ specific ──
    if lang in ("c", "cpp"):
        if "#include" not in code:
            errors.append({
                "line": None,
                "type": "best-practice",
                "friendly": "C/C++ programs typically need `#include` statements at the top.",
                "hint": "Add `#include <stdio.h>` (C) or `#include <iostream>` (C++) at line 1.",
                "severity": "warning",
            })
        if lang == "c" and "main" not in code:
            errors.append({
                "line": None,
                "type": "logic",
                "friendly": "A C program needs a `main()` function as its entry point.",
                "hint": "Add `int main() { ... return 0; }` to your file.",
                "severity": "critical",
            })

    # ── HTML ──
    if lang == "html":
        if "<!DOCTYPE" not in code.upper():
            errors.append({
                "line": 1,
                "type": "best-practice",
                "friendly": "Your HTML file is missing the `<!DOCTYPE html>` declaration.",
                "hint": "Add `<!DOCTYPE html>` as the very first line.",
                "severity": "suggestion",
            })
        if "<title>" not in code.lower():
            errors.append({
                "line": None,
                "type": "best-practice",
                "friendly": "Your HTML page doesn't have a `<title>` tag.",
                "hint": "Add `<title>My Page</title>` inside `<head>`.",
                "severity": "suggestion",
            })

    # ── CSS ──
    if lang == "css":
        opens = code.count("{")
        closes = code.count("}")
        if opens != closes:
            errors.append({
                "line": None,
                "type": "syntax",
                "friendly": f"CSS has {opens} opening braces but {closes} closing ones.",
                "hint": "Every CSS rule needs both `{` and `}`.",
                "severity": "critical",
            })

    # ── Build response ──
    has_errors = len(errors) > 0
    what_went_well = "Great — you wrote actual code! That's the most important step."
    if not has_errors:
        what_went_well = "Clean structure and no obvious issues! Your code looks well-organised."

    motivation_map = {
        "frustrated": "I know it's tough right now — every great programmer has been exactly where you are. You're closer than you think!",
        "sad": "Coding can feel hard, but every expert started as a beginner. Your effort today is building tomorrow's skill.",
        "happy": "Love the energy! Channel that positivity into tackling the next feature.",
        "focused": "You're locked in — keep that momentum going!",
        "neutral": "Steady and consistent wins the race. Keep building!",
    }
    motivation = motivation_map.get(body.emotion or "neutral", motivation_map["neutral"])
    if body.same_code_runs and body.same_code_runs >= 2:
        motivation = (
            "I see you've run this same code a few times. That's persistence! "
            "Try commenting out half the code to isolate the exact issue."
        )

    next_step_options = {
        "javascript": "Try running your code in the browser console to see live output.",
        "python": "Run `python main.py` in the terminal to test your logic.",
        "html": "Open the file in a browser and use DevTools (F12) to inspect.",
        "css": "Link your CSS to an HTML file and reload to see changes.",
        "c": "Compile with `gcc main.c -o main` and run `./main`.",
        "cpp": "Compile with `g++ main.cpp -o main` and run `./main`.",
    }

    return {
        "hasErrors": has_errors,
        "errors": errors,
        "whatWentWell": what_went_well,
        "motivation": motivation,
        "nextStep": next_step_options.get(lang, "Read through your code line by line — out loud if possible."),
        "moodBoost": not has_errors,
    }


# ─── Routes: Session Stats ──────────────────────────────────────────────────────


@app.get("/api/session")
async def get_session():
    """Return current coding session statistics."""
    return SESSION_STATS


@app.post("/api/session/reset")
async def reset_session():
    """Reset session statistics."""
    SESSION_STATS.update({
        "start_time": _now(),
        "analysis_count": 0,
        "errors_fixed": 0,
        "lines_written": 0,
    })
    return {"success": True, "session": SESSION_STATS}


# ─── Routes: Search ─────────────────────────────────────────────────────────────


@app.get("/api/search")
async def search_files(q: str, replace: Optional[str] = None):
    """Search across all files. If `replace` is provided, performs replace-all."""
    if not q or len(q) < 2:
        raise HTTPException(status_code=400, detail="Query must be at least 2 characters")

    results = []
    pattern = re.compile(re.escape(q), re.IGNORECASE)

    for path, file in FS.items():
        content = file.get("content", "")
        lines = content.split("\n")
        matches = [
            {"line_number": i + 1, "line": line, "column": m.start()}
            for i, line in enumerate(lines)
            for m in [pattern.search(line)]
            if m
        ]
        if matches:
            results.append({
                "file": path,
                "match_count": len(matches),
                "matches": matches[:10],  # cap at 10 per file
            })

        if replace is not None and matches:
            FS[path]["content"] = pattern.sub(replace, content)
            FS[path]["modified"] = _now()
            _mark_file_modified(path)

    total = sum(r["match_count"] for r in results)
    return {
        "query": q,
        "replaced_with": replace,
        "total_matches": total,
        "files_affected": len(results),
        "results": results,
    }


# ─── Dev entry-point ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    print("=" * 40)
    print("🌿 MitraIDE — मित्र Python Backend")
    print("🚀 http://localhost:8000")
    print("📖 Docs: http://localhost:8000/docs")
    print("=" * 40)
    uvicorn.run("backend:app", host="0.0.0.0", port=8000, reload=True)
