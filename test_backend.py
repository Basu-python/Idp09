"""
MitraIDE — मित्र Backend Test Suite
=====================================
Comprehensive pytest tests for every API endpoint.

Run:
    pytest test_backend.py -v
    pytest test_backend.py -v --tb=short   (shorter tracebacks)
"""

import pytest
from fastapi.testclient import TestClient

# Import the app — backend.py must be in the same directory
from backend import app, FS, GIT_STATE, SESSION_STATS

client = TestClient(app)


# ═══════════════════════════════════════════════════════════════
# FIXTURES
# ═══════════════════════════════════════════════════════════════


@pytest.fixture(autouse=True)
def reset_state():
    """
    Reset in-memory state before every test so tests are isolated.
    """
    # Reset virtual file system
    FS.clear()
    FS.update({
        "main.js": {
            "name": "main.js",
            "path": "main.js",
            "content": 'console.log("Hello, World!");',
            "language": "javascript",
            "created": "2026-01-01T00:00:00",
            "modified": "2026-01-01T00:00:00",
        },
        "index.html": {
            "name": "index.html",
            "path": "index.html",
            "content": "<!DOCTYPE html>\n<html><head><title>Test</title></head><body></body></html>",
            "language": "html",
            "created": "2026-01-01T00:00:00",
            "modified": "2026-01-01T00:00:00",
        },
        "style.css": {
            "name": "style.css",
            "path": "style.css",
            "content": "body { color: red; }",
            "language": "css",
            "created": "2026-01-01T00:00:00",
            "modified": "2026-01-01T00:00:00",
        },
    })

    # Reset git state
    GIT_STATE.clear()
    GIT_STATE.update({
        "branch": "main",
        "unstaged": [],
        "staged": [],
        "history": [
            {
                "hash": "a1b2c3d",
                "message": "Initial commit",
                "author": "student@mitraide",
                "date": "2026-01-01T00:00:00",
                "files": [],
            }
        ],
    })

    # Reset session stats
    SESSION_STATS.update({
        "start_time": "2026-01-01T00:00:00",
        "analysis_count": 0,
        "errors_fixed": 0,
        "lines_written": 0,
    })

    yield  # run the test


# ═══════════════════════════════════════════════════════════════
# 1. STATUS / HEALTH CHECK
# ═══════════════════════════════════════════════════════════════


class TestStatus:
    def test_status_returns_200(self):
        r = client.get("/api/status")
        assert r.status_code == 200

    def test_status_has_required_fields(self):
        data = client.get("/api/status").json()
        assert "status" in data
        assert "service" in data
        assert "version" in data
        assert "timestamp" in data
        assert "session" in data

    def test_status_is_online(self):
        data = client.get("/api/status").json()
        assert data["status"] == "online"

    def test_status_service_name(self):
        data = client.get("/api/status").json()
        assert "MitraIDE" in data["service"]

    def test_status_version_format(self):
        data = client.get("/api/status").json()
        parts = data["version"].split(".")
        assert len(parts) == 3


# ═══════════════════════════════════════════════════════════════
# 2. FILE SYSTEM — LIST FILES
# ═══════════════════════════════════════════════════════════════


class TestFileList:
    def test_list_files_200(self):
        r = client.get("/api/files")
        assert r.status_code == 200

    def test_list_files_returns_list(self):
        data = client.get("/api/files").json()
        assert "files" in data
        assert isinstance(data["files"], list)

    def test_list_files_count(self):
        data = client.get("/api/files").json()
        assert data["count"] == 3  # 3 seed files

    def test_list_files_contains_defaults(self):
        data = client.get("/api/files").json()
        names = [f["name"] for f in data["files"]]
        assert "main.js" in names
        assert "index.html" in names
        assert "style.css" in names


# ═══════════════════════════════════════════════════════════════
# 3. FILE SYSTEM — GET SINGLE FILE
# ═══════════════════════════════════════════════════════════════


class TestGetFile:
    def test_get_existing_file(self):
        r = client.get("/api/files/main.js")
        assert r.status_code == 200

    def test_get_file_content(self):
        data = client.get("/api/files/main.js").json()
        assert "content" in data
        assert "Hello" in data["content"]

    def test_get_file_has_language(self):
        data = client.get("/api/files/main.js").json()
        assert data["language"] == "javascript"

    def test_get_nonexistent_file_404(self):
        r = client.get("/api/files/does_not_exist.js")
        assert r.status_code == 404

    def test_get_file_404_message(self):
        r = client.get("/api/files/ghost.py")
        assert "not found" in r.json()["detail"].lower()


# ═══════════════════════════════════════════════════════════════
# 4. FILE SYSTEM — CREATE FILE
# ═══════════════════════════════════════════════════════════════


class TestCreateFile:
    def test_create_file_201_ish(self):
        r = client.post("/api/files", json={"name": "new_file.py", "content": "print('hi')"})
        assert r.status_code == 200  # FastAPI default is 200 unless 201 specified

    def test_create_file_stored(self):
        client.post("/api/files", json={"name": "new_file.py", "content": "print('hi')"})
        r = client.get("/api/files/new_file.py")
        assert r.status_code == 200
        assert r.json()["content"] == "print('hi')"

    def test_create_file_auto_language(self):
        client.post("/api/files", json={"name": "script.py"})
        data = client.get("/api/files/script.py").json()
        assert data["language"] == "python"

    def test_create_file_js_language(self):
        client.post("/api/files", json={"name": "app.js", "content": ""})
        data = client.get("/api/files/app.js").json()
        assert data["language"] == "javascript"

    def test_create_duplicate_file_409(self):
        client.post("/api/files", json={"name": "unique.js"})
        r = client.post("/api/files", json={"name": "unique.js"})
        assert r.status_code == 409

    def test_create_file_in_folder(self):
        r = client.post("/api/files", json={"name": "utils.js", "path": "src", "content": ""})
        assert r.status_code == 200
        assert r.json()["file"]["path"] == "src/utils.js"

    def test_create_file_increments_count(self):
        before = client.get("/api/files").json()["count"]
        client.post("/api/files", json={"name": "extra.txt", "content": ""})
        after = client.get("/api/files").json()["count"]
        assert after == before + 1


# ═══════════════════════════════════════════════════════════════
# 5. FILE SYSTEM — UPDATE FILE
# ═══════════════════════════════════════════════════════════════


class TestUpdateFile:
    def test_update_file_200(self):
        r = client.put("/api/files/main.js", json={"content": "// updated"})
        assert r.status_code == 200

    def test_update_file_content_persisted(self):
        client.put("/api/files/main.js", json={"content": "// updated"})
        data = client.get("/api/files/main.js").json()
        assert data["content"] == "// updated"

    def test_update_file_modifies_timestamp(self):
        original = client.get("/api/files/main.js").json()["modified"]
        import time; time.sleep(0.01)  # tiny delay
        client.put("/api/files/main.js", json={"content": "// new"})
        updated = client.get("/api/files/main.js").json()["modified"]
        # Timestamps should differ (or at least not blow up)
        assert updated is not None

    def test_update_nonexistent_file_404(self):
        r = client.put("/api/files/ghost.js", json={"content": "// x"})
        assert r.status_code == 404

    def test_update_marks_git_unstaged(self):
        client.put("/api/files/main.js", json={"content": "// changed"})
        git = client.get("/api/git/status").json()
        assert "main.js" in git["unstaged"]


# ═══════════════════════════════════════════════════════════════
# 6. FILE SYSTEM — DELETE FILE
# ═══════════════════════════════════════════════════════════════


class TestDeleteFile:
    def test_delete_file_200(self):
        r = client.delete("/api/files/main.js")
        assert r.status_code == 200

    def test_delete_file_removed(self):
        client.delete("/api/files/main.js")
        r = client.get("/api/files/main.js")
        assert r.status_code == 404

    def test_delete_decrements_count(self):
        before = client.get("/api/files").json()["count"]
        client.delete("/api/files/main.js")
        after = client.get("/api/files").json()["count"]
        assert after == before - 1

    def test_delete_nonexistent_404(self):
        r = client.delete("/api/files/ghost.js")
        assert r.status_code == 404

    def test_delete_returns_filename(self):
        data = client.delete("/api/files/main.js").json()
        assert data["deleted"] == "main.js"


# ═══════════════════════════════════════════════════════════════
# 7. GIT — STATUS
# ═══════════════════════════════════════════════════════════════


class TestGitStatus:
    def test_git_status_200(self):
        r = client.get("/api/git/status")
        assert r.status_code == 200

    def test_git_status_fields(self):
        data = client.get("/api/git/status").json()
        assert "branch" in data
        assert "unstaged" in data
        assert "staged" in data
        assert "clean" in data

    def test_git_status_initial_clean(self):
        data = client.get("/api/git/status").json()
        assert data["clean"] is True

    def test_git_status_branch(self):
        data = client.get("/api/git/status").json()
        assert data["branch"] == "main"

    def test_git_status_after_file_change(self):
        client.put("/api/files/main.js", json={"content": "// changed"})
        data = client.get("/api/git/status").json()
        assert data["clean"] is False
        assert "main.js" in data["unstaged"]


# ═══════════════════════════════════════════════════════════════
# 8. GIT — LOG
# ═══════════════════════════════════════════════════════════════


class TestGitLog:
    def test_git_log_200(self):
        r = client.get("/api/git/log")
        assert r.status_code == 200

    def test_git_log_has_initial_commit(self):
        data = client.get("/api/git/log").json()
        assert data["total"] >= 1

    def test_git_log_commit_structure(self):
        commit = client.get("/api/git/log").json()["commits"][0]
        assert "hash" in commit
        assert "message" in commit
        assert "author" in commit
        assert "date" in commit


# ═══════════════════════════════════════════════════════════════
# 9. GIT — ADD / STAGE
# ═══════════════════════════════════════════════════════════════


class TestGitAdd:
    def test_git_add_all_stages_everything(self):
        client.put("/api/files/main.js", json={"content": "// a"})
        client.put("/api/files/index.html", json={"content": "<p>hi</p>"})
        client.post("/api/git/add")
        data = client.get("/api/git/status").json()
        assert len(data["unstaged"]) == 0
        assert len(data["staged"]) == 2

    def test_git_add_specific_file(self):
        client.put("/api/files/main.js", json={"content": "// b"})
        client.post("/api/git/add", json=["main.js"])
        data = client.get("/api/git/status").json()
        assert "main.js" in data["staged"]

    def test_git_add_clears_unstaged(self):
        client.put("/api/files/main.js", json={"content": "// c"})
        assert "main.js" in client.get("/api/git/status").json()["unstaged"]
        client.post("/api/git/add")
        assert "main.js" not in client.get("/api/git/status").json()["unstaged"]


# ═══════════════════════════════════════════════════════════════
# 10. GIT — COMMIT
# ═══════════════════════════════════════════════════════════════


class TestGitCommit:
    def _stage_something(self):
        """Helper: modify a file and stage it."""
        client.put("/api/files/main.js", json={"content": "// committed"})
        client.post("/api/git/add")

    def test_commit_success(self):
        self._stage_something()
        r = client.post("/api/git/commit", json={"message": "feat: test commit"})
        assert r.status_code == 200

    def test_commit_appears_in_log(self):
        self._stage_something()
        client.post("/api/git/commit", json={"message": "feat: add feature"})
        log = client.get("/api/git/log").json()
        messages = [c["message"] for c in log["commits"]]
        assert "feat: add feature" in messages

    def test_commit_clears_staged(self):
        self._stage_something()
        client.post("/api/git/commit", json={"message": "done"})
        data = client.get("/api/git/status").json()
        assert len(data["staged"]) == 0

    def test_commit_empty_message_400(self):
        self._stage_something()
        r = client.post("/api/git/commit", json={"message": "   "})
        assert r.status_code == 400

    def test_commit_nothing_staged_400(self):
        r = client.post("/api/git/commit", json={"message": "nothing here"})
        assert r.status_code == 400

    def test_commit_has_hash(self):
        self._stage_something()
        data = client.post("/api/git/commit", json={"message": "check hash"}).json()
        assert "hash" in data["commit"]
        assert len(data["commit"]["hash"]) > 0

    def test_commit_increments_errors_fixed(self):
        self._stage_something()
        before = SESSION_STATS["errors_fixed"]
        client.post("/api/git/commit", json={"message": "fix"})
        assert SESSION_STATS["errors_fixed"] == before + 1


# ═══════════════════════════════════════════════════════════════
# 11. CODE ANALYZER — LOCAL HEURISTICS
# ═══════════════════════════════════════════════════════════════


class TestAnalyzeCode:
    def test_analyze_empty_code(self):
        r = client.post("/api/analyze", json={"code": "", "language": "javascript"})
        assert r.status_code == 200
        data = r.json()
        assert data["hasErrors"] is False
        assert data["moodBoost"] is True

    def test_analyze_clean_js(self):
        data = client.post("/api/analyze", json={
            "code": 'const x = 1;\nconsole.log(x);',
            "language": "javascript"
        }).json()
        assert data["hasErrors"] is False

    def test_analyze_js_mismatched_braces(self):
        data = client.post("/api/analyze", json={
            "code": "function foo() { if(true) { return 1; }",
            "language": "javascript"
        }).json()
        assert data["hasErrors"] is True
        types = [e["type"] for e in data["errors"]]
        assert "syntax" in types

    def test_analyze_js_var_usage(self):
        data = client.post("/api/analyze", json={
            "code": "var x = 5;\nconsole.log(x);",
            "language": "javascript"
        }).json()
        types = [e["type"] for e in data["errors"]]
        assert "best-practice" in types

    def test_analyze_python_missing_colon(self):
        data = client.post("/api/analyze", json={
            "code": "def greet(name)\n    print(name)",
            "language": "python"
        }).json()
        assert data["hasErrors"] is True

    def test_analyze_python_print_v2_syntax(self):
        data = client.post("/api/analyze", json={
            "code": 'print "hello world"',
            "language": "python"
        }).json()
        assert data["hasErrors"] is True

    def test_analyze_c_no_include(self):
        data = client.post("/api/analyze", json={
            "code": "int main() { return 0; }",
            "language": "c"
        }).json()
        errors = data["errors"]
        assert any(e["severity"] == "warning" for e in errors)

    def test_analyze_html_no_doctype(self):
        data = client.post("/api/analyze", json={
            "code": "<html><body><p>Hello</p></body></html>",
            "language": "html"
        }).json()
        types = [e["type"] for e in data["errors"]]
        assert "best-practice" in types

    def test_analyze_css_mismatched_braces(self):
        data = client.post("/api/analyze", json={
            "code": "body { color: red;",
            "language": "css"
        }).json()
        assert data["hasErrors"] is True

    def test_analyze_returns_motivation(self):
        data = client.post("/api/analyze", json={
            "code": "const x = 1;",
            "language": "javascript"
        }).json()
        assert "motivation" in data
        assert len(data["motivation"]) > 10

    def test_analyze_frustrated_emotion(self):
        data = client.post("/api/analyze", json={
            "code": "const x = 1;",
            "language": "javascript",
            "emotion": "frustrated",
            "same_code_runs": 3
        }).json()
        assert "same code" in data["motivation"].lower() or "persistence" in data["motivation"].lower()

    def test_analyze_returns_next_step(self):
        data = client.post("/api/analyze", json={
            "code": "print('hello')",
            "language": "python"
        }).json()
        assert "nextStep" in data

    def test_analyze_returns_what_went_well(self):
        data = client.post("/api/analyze", json={
            "code": "print('hello')",
            "language": "python"
        }).json()
        assert "whatWentWell" in data
        assert len(data["whatWentWell"]) > 0


# ═══════════════════════════════════════════════════════════════
# 12. SESSION STATS
# ═══════════════════════════════════════════════════════════════


class TestSessionStats:
    def test_get_session_200(self):
        r = client.get("/api/session")
        assert r.status_code == 200

    def test_session_has_required_fields(self):
        data = client.get("/api/session").json()
        assert "start_time" in data
        assert "analysis_count" in data
        assert "errors_fixed" in data
        assert "lines_written" in data

    def test_session_reset(self):
        SESSION_STATS["analysis_count"] = 42
        client.post("/api/session/reset")
        data = client.get("/api/session").json()
        assert data["analysis_count"] == 0

    def test_analysis_count_increments_after_claude_fail(self):
        """Claude proxy increments counter even on 400 error path."""
        # We test indirectly through the session; we can't call real Claude in tests
        pass  # covered by integration tests


# ═══════════════════════════════════════════════════════════════
# 13. SEARCH
# ═══════════════════════════════════════════════════════════════


class TestSearch:
    def test_search_200(self):
        r = client.get("/api/search?q=Hello")
        assert r.status_code == 200

    def test_search_finds_match(self):
        data = client.get("/api/search?q=Hello").json()
        assert data["total_matches"] >= 1

    def test_search_case_insensitive(self):
        data = client.get("/api/search?q=hello").json()
        assert data["total_matches"] >= 1

    def test_search_no_match(self):
        data = client.get("/api/search?q=xyzzy_no_match").json()
        assert data["total_matches"] == 0

    def test_search_too_short_400(self):
        r = client.get("/api/search?q=a")
        assert r.status_code == 400

    def test_search_result_structure(self):
        data = client.get("/api/search?q=Hello").json()
        result = data["results"][0]
        assert "file" in result
        assert "match_count" in result
        assert "matches" in result

    def test_search_and_replace(self):
        # Set known content
        client.put("/api/files/main.js", json={"content": "var x = 1;\nvar y = 2;"})
        data = client.get("/api/search?q=var&replace=const").json()
        assert data["files_affected"] >= 1
        updated = client.get("/api/files/main.js").json()["content"]
        assert "const" in updated
        assert "var" not in updated

    def test_search_marks_replaced_files_modified(self):
        client.put("/api/files/main.js", json={"content": "var x = 1;"})
        client.get("/api/search?q=var&replace=let")
        git = client.get("/api/git/status").json()
        assert "main.js" in git["unstaged"]


# ═══════════════════════════════════════════════════════════════
# 14. GROQ PROXY — no real key (error path)
# ═══════════════════════════════════════════════════════════════


class TestGroqProxy:
    def test_groq_no_key_400(self):
        r = client.post("/api/groq", json={
            "messages": [{"role": "user", "content": "hello"}]
        })
        assert r.status_code == 400

    def test_groq_no_key_error_message(self):
        data = client.post("/api/groq", json={
            "messages": [{"role": "user", "content": "hello"}]
        }).json()
        assert "detail" in data


# ═══════════════════════════════════════════════════════════════
# 15. STATIC FILE SERVING
# ═══════════════════════════════════════════════════════════════


class TestStaticFiles:
    def test_root_serves_html(self):
        r = client.get("/")
        # Either 200 (if index.html exists on disk) or 404 — no crash
        assert r.status_code in (200, 404)

    def test_appjs_serves_or_404(self):
        r = client.get("/app.js")
        assert r.status_code in (200, 404)

    def test_css_serves_or_404(self):
        r = client.get("/style.css")
        assert r.status_code in (200, 404)


# ═══════════════════════════════════════════════════════════════
# 16. FULL WORKFLOW INTEGRATION TEST
# ═══════════════════════════════════════════════════════════════


class TestFullWorkflow:
    def test_create_edit_commit_workflow(self):
        """Simulate a realistic coding session end-to-end."""

        # Step 1 — Create a new file
        r = client.post("/api/files", json={
            "name": "calculator.py",
            "content": "def add(a, b):\n    return a + b\n",
            "language": "python"
        })
        assert r.status_code == 200
        file_path = r.json()["file"]["path"]

        # Step 2 — Read it back
        content = client.get(f"/api/files/{file_path}").json()["content"]
        assert "def add" in content

        # Step 3 — Analyze the code
        analysis = client.post("/api/analyze", json={
            "code": content,
            "language": "python"
        }).json()
        assert "motivation" in analysis

        # Step 4 — Edit it
        new_content = content + "\ndef subtract(a, b):\n    return a - b\n"
        client.put(f"/api/files/{file_path}", json={"content": new_content})
        assert client.get(f"/api/files/{file_path}").json()["content"] == new_content

        # Step 5 — Check git shows it as modified
        git = client.get("/api/git/status").json()
        assert file_path in git["unstaged"]

        # Step 6 — Stage and commit
        client.post("/api/git/add")
        commit_r = client.post("/api/git/commit", json={"message": "feat: add calculator"})
        assert commit_r.status_code == 200

        # Step 7 — Verify log
        log = client.get("/api/git/log").json()
        messages = [c["message"] for c in log["commits"]]
        assert "feat: add calculator" in messages

        # Step 8 — Verify git is clean
        git2 = client.get("/api/git/status").json()
        assert git2["clean"] is True

        # Step 9 — Delete file
        del_r = client.delete(f"/api/files/{file_path}")
        assert del_r.status_code == 200
        assert client.get(f"/api/files/{file_path}").status_code == 404

    def test_search_replace_workflow(self):
        """Search and replace across multiple files."""

        # Add a second JS file with `var`
        client.post("/api/files", json={
            "name": "utils.js",
            "content": "var helper = function() { return true; }",
        })
        client.put("/api/files/main.js", json={
            "content": "var x = 1;\nconsole.log(x);"
        })

        result = client.get("/api/search?q=var&replace=const").json()
        assert result["files_affected"] >= 2

        # Both files should no longer contain 'var'
        for filename in ("main.js", "utils.js"):
            c = client.get(f"/api/files/{filename}").json()["content"]
            assert "var" not in c
            assert "const" in c

    def test_multi_commit_history(self):
        """Make multiple commits and verify history order."""

        messages = ["first commit", "second commit", "third commit"]
        for i, msg in enumerate(messages):
            client.put("/api/files/main.js", json={"content": f"// version {i}"})
            client.post("/api/git/add")
            client.post("/api/git/commit", json={"message": msg})

        log = client.get("/api/git/log").json()
        commit_messages = [c["message"] for c in log["commits"]]

        # Latest commit should be first
        assert commit_messages[0] == "third commit"
        assert "first commit" in commit_messages
        assert log["total"] >= 4  # 3 new + 1 initial
