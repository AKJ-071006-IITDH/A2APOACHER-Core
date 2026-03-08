"""
A2APOACHER — A2A JSON-RPC 2.0 HTTP Server + CLI mode.

Run as server (default):
    python -m src --host 0.0.0.0 --port 5000

Run as CLI:
    python -m src --cli -j "Job description..." -l "India"
"""
import argparse
import sys
import os
import json
import uuid
from datetime import datetime, timezone

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.agent import app as workflow_app, run_workflow


# ──────────────────────── FastAPI A2A Server ────────────────────────

server = FastAPI(title="A2APOACHER Sourcing Agent")


@server.post("/")
async def a2a_endpoint(request: Request):
    """Handle A2A JSON-RPC 2.0 message/send requests."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(content={
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32700, "message": "Parse error"}
        }, status_code=400)

    rpc_id = body.get("id")
    method = body.get("method")

    if method != "message/send":
        return JSONResponse(content={
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"}
        })

    try:
        params = body.get("params", {})
        message = params.get("message", {})
        parts = message.get("parts", [])
        user_text = ""
        for part in parts:
            if part.get("kind") == "text":
                user_text += part.get("text", "")

        if not user_text.strip():
            return JSONResponse(content={
                "jsonrpc": "2.0",
                "id": rpc_id,
                "error": {"code": -32602, "message": "Empty message text"}
            })

        # Run the workflow with the user message
        result_text = run_workflow(user_text)

        task_id = str(uuid.uuid4())
        artifact_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        return JSONResponse(content={
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "id": task_id,
                "kind": "task",
                "status": {"state": "completed", "timestamp": now},
                "artifacts": [{
                    "id": artifact_id,
                    "kind": "text",
                    "parts": [{"kind": "text", "text": result_text}]
                }]
            }
        })
    except Exception as e:
        return JSONResponse(content={
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {"code": -32000, "message": str(e)}
        }, status_code=500)


@server.get("/")
async def health():
    return {"status": "ok", "agent": "A2APOACHER Sourcing Agent"}


# ──────────────────────── CLI Mode ──────────────────────────────────

def cli_main():
    parser = argparse.ArgumentParser(description="A2APOACHER: AI Candidate Sourcing Agent (GitHub Edition)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("-j", "--jd", type=str, help="The Job Description as a text string")
    group.add_argument("-f", "--file", type=str, help="Path to a text file containing the Job Description")

    parser.add_argument("-l", "--location", type=str, required=True, help="Target country or city for the search")
    parser.add_argument("-n", "--top-n", type=int, default=10, help="Number of top candidates to return (default: 10)")

    args = parser.parse_args(sys.argv[2:])  # skip '--cli'

    jd_text = ""
    if args.file:
        if not os.path.exists(args.file):
            print(f"❌ Error: File '{args.file}' not found.")
            sys.exit(1)
        with open(args.file, "r", encoding="utf-8") as file:
            jd_text = file.read()
    else:
        jd_text = args.jd

    initial_state = {
        "original_jd": jd_text,
        "hr_location": args.location,
        "top_n": args.top_n,
        "job_profile": None,
        "raw_candidates": [],
        "final_top_10": []
    }

    print("🚀 Starting A2APOACHER Workflow (100% Free API Stack)...")
    final_state = workflow_app.invoke(initial_state)

    print("\n🏆 FINAL TOP CANDIDATES 🏆")
    print(f"{'Name':<25} | {'Company':<25} | {'GitHub Username':<18} | {'Score'}")
    print("-" * 85)
    for cand in final_state["final_top_10"]:
        print(f"{cand.name[:24]:<25} | {cand.company_name[:24]:<25} | {cand.github_username:<18} | {cand.capability_score}")


# ──────────────────────── Entry Point ───────────────────────────────

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        cli_main()
    else:
        # Parse optional --host / --port for server mode
        parser = argparse.ArgumentParser(description="A2APOACHER A2A Server")
        parser.add_argument("--host", type=str, default="0.0.0.0", help="Bind host")
        parser.add_argument("--port", type=int, default=5000, help="Bind port")
        args = parser.parse_args()
        print(f"🚀 Starting A2APOACHER A2A Server on {args.host}:{args.port}")
        uvicorn.run(server, host=args.host, port=args.port)


if __name__ == "__main__":
    main()