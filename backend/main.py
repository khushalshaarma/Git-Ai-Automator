import os
import logging
import shutil
import tempfile
from typing import List

from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, RedirectResponse
from traceback import format_exc
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests
from dotenv import load_dotenv
from git import Repo
from git.exc import GitCommandError
from generate_code import generate_code

load_dotenv()

# Read envs and normalize (strip surrounding quotes if present)
def _env(name: str, default: str = "") -> str:
    v = os.getenv(name, default)
    if isinstance(v, str):
        v = v.strip()
        if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
            v = v[1:-1]
    return v

GITHUB_CLIENT_ID = _env("GITHUB_CLIENT_ID")
GITHUB_CLIENT_SECRET = _env("GITHUB_CLIENT_SECRET")
BACKEND_BASE_URL = os.getenv("BACKEND_BASE_URL", "http://localhost:8000")

# Allow a local "demo" mode so the app can run without real GitHub OAuth creds.
# If the env vars are missing or clearly placeholder values (like 'demo_client_id'),
# the backend will redirect login to the frontend with a demo token instead of
# performing a real GitHub OAuth redirect. This avoids GitHub returning 404s
# during local development when the OAuth app isn't configured.
DEMO_MODE = False
if not GITHUB_CLIENT_ID or not GITHUB_CLIENT_SECRET:
    logging.warning("GITHUB_CLIENT_ID/SECRET not set — starting in DEMO mode")
    DEMO_MODE = True
elif str(GITHUB_CLIENT_ID).lower().startswith("demo") or str(GITHUB_CLIENT_SECRET).lower().startswith("demo"):
    logging.warning("GITHUB_CLIENT_ID/SECRET look like demo values — starting in DEMO mode")
    DEMO_MODE = True
else:
    logging.info("GitHub OAuth credentials found — running in real mode")

app = FastAPI()


@app.exception_handler(Exception)
def _handle_exception(request: Request, exc: Exception):
    # Preserve HTTPException responses so handlers that raise HTTPException
    # (for example to return 400 on git clone failure) keep their status
    # code instead of being converted to a 500. For other exceptions return
    # a 500 with the traceback (handy during development).
    if isinstance(exc, HTTPException):
        # exc.detail may be any type; normalize to a simple JSON shape
        return JSONResponse(status_code=exc.status_code, content={
            "error": "http_error",
            "detail": exc.detail,
        })

    logging.exception("Unhandled exception: %s", exc)
    return JSONResponse(status_code=500, content={
        "error": "internal_server_error",
        "detail": str(exc),
        "trace": format_exc()
    })

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store for access tokens (for demo only)
TOKENS = {}


class RepoItem(BaseModel):
    name: str
    full_name: str
    clone_url: str


class RunAIRequest(BaseModel):
    owner: str
    repo: str
    clone_url: str
    branch: str = "main"
    prompt: str
    token: str


class PushRequest(BaseModel):
    owner: str
    repo: str
    local_path: str
    branch: str = "main"
    commit_message: str
    token: str


@app.get("/login")
def login():
    # In demo mode we don't redirect to GitHub (which will 404 when the OAuth
    # app isn't configured). Instead send the user back to the frontend with a
    # short-lived demo token so the UI can proceed as if logged in.
    frontend = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")
    if DEMO_MODE:
        demo_token = "demo_token_123"
        redirect_url = f"{frontend.rstrip('/')}" + f"/dashboard?token={demo_token}"
        return RedirectResponse(redirect_url)

    url = (
        f"https://github.com/login/oauth/authorize?client_id={GITHUB_CLIENT_ID}"
        f"&scope=repo"
    )
    return RedirectResponse(url)


@app.get("/oauth-callback")
def oauth_callback(code: str):
    """Exchange code for access token and redirect back to the frontend.

    For this demo we simply redirect the browser to the frontend dashboard
    with the access token in the query string so the frontend can pick it up
    and use it to call the backend proxies. This is NOT secure in production
    but keeps the developer flow simple for the example app.
    """
    # Demo mode: skip exchanging code with GitHub and return a demo token.
    if DEMO_MODE:
        frontend = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")
        demo_token = "demo_token_123"
        redirect_url = f"{frontend.rstrip('/')}" + f"/dashboard?token={demo_token}"
        return RedirectResponse(redirect_url)

    token_url = "https://github.com/login/oauth/access_token"
    data = {
        "client_id": GITHUB_CLIENT_ID,
        "client_secret": GITHUB_CLIENT_SECRET,
        "code": code,
    }
    headers = {"Accept": "application/json"}
    resp = requests.post(token_url, data=data, headers=headers)
    resp.raise_for_status()
    # GitHub may return JSON or form-encoded text depending on Accept header
    access_token = None
    try:
        j = resp.json()
        access_token = j.get("access_token")
    except Exception:
        # fallback: parse urlencoded response
        from urllib.parse import parse_qs

        parsed = parse_qs(resp.text)
        if "access_token" in parsed:
            access_token = parsed["access_token"][0]

    if not access_token:
        # Log the full response for debugging and redirect to frontend with error
        logging.error("GitHub token exchange failed: status=%s text=%s", resp.status_code, resp.text)
        frontend = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")
        # Redirect back to frontend with error so the UI can show it (do not expose secret)
        redirect_url = f"{frontend.rstrip('/')}" + f"/dashboard?error=oauth_failed&detail={requests.utils.requote_uri(resp.text) }"
        return RedirectResponse(redirect_url)

    frontend = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000")
    # Redirect the user's browser to the frontend dashboard with token in query
    redirect_url = f"{frontend.rstrip('/')}" + f"/dashboard?token={access_token}"
    return RedirectResponse(redirect_url)


@app.get("/repos")
def list_repos(token: str):
    # Demo mode: return mock repos so the UI works without GitHub OAuth
    if DEMO_MODE or (isinstance(token, str) and token.startswith("demo")):
        demo = [
            {"name": "example", "full_name": "mukun/example", "clone_url": "https://github.com/mukun/example.git"},
            {"name": "demo-repo", "full_name": "mukun/demo-repo", "clone_url": "https://github.com/mukun/demo-repo.git"},
        ]
        return [RepoItem(name=r["name"], full_name=r["full_name"], clone_url=r["clone_url"]) for r in demo]

    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
    resp = requests.get("https://api.github.com/user/repos", headers=headers, params={"per_page": 200})
    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    items = []
    for r in resp.json():
        items.append(RepoItem(name=r["name"], full_name=r["full_name"], clone_url=r["clone_url"]))
    return items


@app.post("/run-ai")
def run_ai(req: RunAIRequest):
    # Clone repo to temp
    tmpdir = tempfile.mkdtemp(prefix="ai_repo_")
    # Embed token in clone URL for private repos (note: security risk)
    clone_url = req.clone_url
    if req.clone_url.startswith("https://") and req.token:
        parts = req.clone_url.split("https://")
        # don't log token; build an auth URL for git
        clone_url = f"https://{req.token}@{parts[1]}"

    # Try to clone the requested branch. If the remote doesn't have that
    # branch (common when 'main' vs 'master' mismatches), fall back to
    # cloning the repository default branch so the UI can still operate.
    try:
        repo = Repo.clone_from(clone_url, tmpdir, branch=req.branch)
    except GitCommandError as e:
        msg = str(e)
        logging.warning("git clone for branch '%s' failed: %s", req.branch, msg)
        # Detect the specific "Remote branch X not found" case and retry
        if "Remote branch" in msg and "not found in upstream" in msg:
            try:
                logging.info("Falling back to cloning default branch for %s", req.clone_url)
                repo = Repo.clone_from(clone_url, tmpdir)
            except Exception as e2:
                logging.exception("git clone fallback failed for %s", req.clone_url)
                raise HTTPException(status_code=400, detail=f"git_clone_failed: {str(e2)}")
        else:
            logging.exception("git clone failed for %s", req.clone_url)
            raise HTTPException(status_code=400, detail=f"git_clone_failed: {msg}")
    except Exception as e:
        logging.exception("git clone failed for %s", req.clone_url)
        raise HTTPException(status_code=400, detail=f"git_clone_failed: {str(e)}")

    # Walk files and read contents
    files = []
    for root, _, filenames in os.walk(tmpdir):
        # skip .git
        if ".git" in root:
            continue
        for fn in filenames:
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, tmpdir)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
            except Exception:
                continue
            files.append((rel, content))

    # Call AI (mocked)
    diffs = generate_code(req.prompt, files)

    changed_files = []
    for rel, new_content in diffs.items():
        abs_path = os.path.join(tmpdir, rel)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        changed_files.append(rel)

    # Save staging area path in TOKENS store for later push
    key = f"{req.owner}/{req.repo}"
    TOKENS[key] = {"path": tmpdir, "branch": req.branch}

    # Create simple diffs via git
    repo.index.add(changed_files)
    diffs_text = repo.git.diff("--staged")

    # If the AI wrote a suggested commit message file, read it and return it
    commit_msg_suggestion = None
    try:
        commit_msg_rel = "AI_COMMIT_MESSAGE.txt"
        if commit_msg_rel in changed_files:
            commit_path = os.path.join(tmpdir, commit_msg_rel)
            try:
                with open(commit_path, "r", encoding="utf-8") as cf:
                    commit_msg_suggestion = cf.read()
            except Exception:
                commit_msg_suggestion = None
    except Exception:
        commit_msg_suggestion = None

    return {"changed_files": changed_files, "diff": diffs_text, "local_path": tmpdir, "commit_message_suggestion": commit_msg_suggestion}


@app.post("/push")
def push(req: PushRequest):
    # Use provided local_path
    if not os.path.exists(req.local_path):
        raise HTTPException(status_code=400, detail="local_path not found")
    repo = Repo(req.local_path)

    # Stage all
    repo.git.add(all=True)
    # If the AI created a helper commit message file, remove it from the index
    # so it doesn't end up in the repository. The commit message will be read
    # and supplied by the client instead.
    try:
        commit_msg_rel = "AI_COMMIT_MESSAGE.txt"
        commit_msg_abs = os.path.join(req.local_path, commit_msg_rel)
        if os.path.exists(commit_msg_abs):
            try:
                repo.git.rm("--cached", commit_msg_rel)
            except Exception:
                # best-effort only
                logging.info("Could not remove AI commit message from index")
            try:
                os.remove(commit_msg_abs)
            except Exception:
                logging.info("Could not remove AI commit message file from working tree")
    except Exception:
        pass
    # Commit
    repo.index.commit(req.commit_message)

    # Push using token in remote URL for auth (demo only)
    origin = repo.remotes.origin
    # Determine branch to push: prefer the branch stored during /run-ai
    key = f"{req.owner}/{req.repo}"
    stored = TOKENS.get(key, {})
    actual_branch = stored.get("branch") or req.branch

    # If local repo has no local branch matching actual_branch (or we're
    # in a detached HEAD), push the current HEAD to the remote branch name
    # using refspec "HEAD:refs/heads/<branch>". Otherwise push the local
    # branch directly.
    try:
        need_head_push = False
        try:
            if repo.head.is_detached:
                need_head_push = True
            else:
                local_name = repo.active_branch.name
                if local_name != actual_branch:
                    # local branch name differs from requested; if the
                    # requested branch doesn't exist locally we will push
                    # HEAD to that remote branch.
                    if actual_branch not in [b.name for b in repo.branches]:
                        need_head_push = True
        except Exception:
            # Be conservative: if we cannot determine branch info push HEAD
            need_head_push = True

        # Modify origin URL to inject token if needed
        url = origin.url
        if url.startswith("https://") and req.token:
            # Build a clean push URL and invoke git push with that URL as the
            # remote to avoid mutating the repo config (and avoid hostname
            # parsing issues seen previously). Use urllib.parse when
            # available to avoid malformed netlocs.
            try:
                from urllib.parse import urlparse

                parsed = urlparse(url)
                host = parsed.hostname or ""
                if parsed.port:
                    host = f"{host}:{parsed.port}"
                # Ensure path is present and doesn't accidentally include the
                # hostname (defensive). The canonical push URL looks like:
                # https://<token>@github.com/owner/repo.git
                path = parsed.path or ""
                if not path.startswith("/"):
                    path = "/" + path
                push_url = f"{parsed.scheme}://{req.token}@{host}{path}"
            except Exception:
                # Fallback: naive string replacement
                parts = url.split("https://")
                push_url = f"https://{req.token}@{parts[1]}"

            try:
                # Percent-encode the token to avoid illegal characters
                from urllib.parse import quote

                token_enc = quote(req.token, safe="")
                push_url = push_url.replace(f"://{req.token}@", f"://{token_enc}@")

                # Log a masked URL for debugging without exposing the token
                try:
                    masked = push_url.replace(token_enc, "***")
                except Exception:
                    masked = "https://***@<host>/<repo>"
                logging.info("Attempting git push using push_url: %s", masked)

                if need_head_push:
                    repo.git.push(push_url, f"HEAD:refs/heads/{actual_branch}")
                else:
                    repo.git.push(push_url, actual_branch)
            except GitCommandError as e:
                logging.warning("Push via explicit URL failed: %s", e)
                # As a fallback, temporarily set origin URL and push using
                # GitPython remotes API (some libgit2 backends behave better
                # when the remote is configured). Restore original URL when done.
                try:
                    old_url = origin.url
                    origin.set_url(push_url)
                    try:
                        if need_head_push:
                            origin.push(refspec=f"HEAD:refs/heads/{actual_branch}")
                        else:
                            origin.push(refspec=actual_branch)
                    finally:
                        origin.set_url(old_url)
                except Exception as e2:
                    logging.exception("git push fallback also failed: %s", e2)
                    # Surface the original error to the client for debugging
                    raise
        else:
            if need_head_push:
                origin.push(refspec=f"HEAD:refs/heads/{actual_branch}")
            else:
                origin.push(refspec=actual_branch)
    except GitCommandError as e:
        logging.exception("git push failed: %s", e)
        raise HTTPException(status_code=400, detail=f"git_push_failed: {str(e)}")

    return {"status": "pushed"}


@app.get("/status")
def status(owner: str, repo: str):
    key = f"{owner}/{repo}"
    info = TOKENS.get(key)
    if not info:
        return {"status": "idle"}
    return {"status": "ready", "local_path": info["path"], "branch": info["branch"]}
