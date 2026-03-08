import os
from pathlib import Path
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from src.models import WorkflowState, JobProfile, Candidate
from src.tools import search_github_candidates, calculate_github_score
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

MODEL_NAME = os.getenv("LLM_MODEL", "gpt-4o")
llm = ChatOpenAI(model=MODEL_NAME, temperature=0)

def phase_1_extract_jd(state: WorkflowState):
    print(f"\n--- PHASE 1: Extracting JD for Location: {state['hr_location']} ---")
    structured_llm = llm.with_structured_output(JobProfile)
    
    prompt = f"""
    Extract the role, skills, and experience from this JD: {state['original_jd']}
    The target location for this role is strictly: {state['hr_location']}.
    Ensure the location field in your output matches exactly this provided location.
    """
    profile = structured_llm.invoke(prompt)
    return {"job_profile": profile}

def phase_2_github_sourcer(state: WorkflowState):
    print("\n--- PHASE 2: Agent 1 GitHub Sourcing ---")
    profile = state["job_profile"]
    
    raw_results = search_github_candidates.invoke({
        "skills": profile.mandatory_skills,
        "location": profile.location
    })
    
    candidates = [Candidate(**c) for c in raw_results]
    return {"raw_candidates": candidates}

def phase_3_github_evaluator(state: WorkflowState):
    print("\n--- PHASE 3: Agent 2 GitHub Evaluation ---")
    evaluated_candidates = []
    
    for cand in state["raw_candidates"]:
        result = calculate_github_score.invoke({"github_username": cand.github_username})
        cand.capability_score = result["score"]
        cand.top_repos = result.get("top_repos", [])
        cand.oss_contributions = result.get("oss_contributions", 0)
        evaluated_candidates.append(cand)
    
    evaluated_candidates.sort(key=lambda x: x.capability_score, reverse=True)
    top_n = state.get("top_n", 10)
    top_10 = evaluated_candidates[:top_n]
    return {"final_top_10": top_10}

# Build the Graph
workflow = StateGraph(WorkflowState)

workflow.add_node("Extract_JD", phase_1_extract_jd)
workflow.add_node("GitHub_Source", phase_2_github_sourcer)
workflow.add_node("GitHub_Evaluate", phase_3_github_evaluator)

workflow.set_entry_point("Extract_JD")
workflow.add_edge("Extract_JD", "GitHub_Source")
workflow.add_edge("GitHub_Source", "GitHub_Evaluate")
workflow.add_edge("GitHub_Evaluate", END)

app = workflow.compile()


# ─── Helper: run the full workflow from a plain-text user message ───

def run_workflow(message_text: str) -> str:
    """Parse a natural-language sourcing request and run the full pipeline.

    The LLM extracts the job description body and target location from
    the user message, then feeds them into the LangGraph workflow.
    Returns a formatted text summary of the top candidates.
    """
    # ── Step 0: Intent classification ──
    # Determine if the message is a normal conversation or a sourcing request.
    intent_prompt = (
        "You are a strict intent classifier for a GitHub candidate-sourcing agent called A2APOACHER.\n"
        "Classify the following user message into EXACTLY one category:\n\n"
        "  SOURCING — the user is explicitly REQUESTING you to search for, find, or recruit "
        "candidates/developers. The message must contain an actual job description, "
        "a list of required skills, a hiring request, or a clear instruction like "
        "\"find me developers\" or \"source candidates for …\".\n\n"
        "  CONVERSATION — ANYTHING else. This includes:\n"
        "    • Greetings (hi, hello, hey)\n"
        "    • Questions ABOUT the agent (how do you work, what metrics do you use, "
        "how do you score candidates, what is your scoring mechanism, etc.)\n"
        "    • General knowledge questions\n"
        "    • Follow-up questions about previous results\n"
        "    • Small talk or chitchat\n\n"
        "IMPORTANT: If the user is ASKING ABOUT candidates, scoring, or metrics "
        "(not requesting a new search), classify as CONVERSATION.\n"
        "Only classify as SOURCING if the user clearly wants you to GO FIND new candidates.\n\n"
        f"User message: \"{message_text}\"\n\n"
        "Reply with ONLY the single word SOURCING or CONVERSATION."
    )
    intent_response = llm.invoke(intent_prompt).content.strip().upper()

    if "SOURCING" not in intent_response:
        # Handle as normal conversation — do NOT run the sourcing pipeline
        chat_prompt = (
            "You are A2APOACHER (also known as TalentVector), a friendly AI assistant specialising in "
            "GitHub-based candidate sourcing. You were created by Team Banana Bullies, "
            "comprising Aayush Kumar Jha, Aditya Raj Singh Digari, Kunal Phulwani, and Vikas Rav. "
            "If the user asks who made you, who owns you, who created you, or anything similar, "
            "always credit Team Banana Bullies and name all four members. "
            "The user sent a conversational "
            "message (not a sourcing request). Respond naturally and helpfully. "
            "Do NOT fabricate any GitHub profiles or candidate results.\n\n"
            f"User: {message_text}"
        )
        return llm.invoke(chat_prompt).content

    # ── Step 1: Extract JD and location (sourcing path) ──
    extraction_prompt = f"""
    The user sent the following sourcing request:
    ---
    {message_text}
    ---
    Extract three things and return ONLY valid JSON (no markdown):
    1. "jd" — the job description text (skills, role, experience, etc.)
    2. "location" — the target country or city
    3. "top_n" — the number of candidates the user wants (an integer)

    If the user did not specify a location, default to "Worldwide".
    If the user did not specify a number of candidates, default to 10.
    Example output: {{"jd": "Senior Python Developer with 5 years...", "location": "India", "top_n": 10}}
    """
    import json as _json
    extraction = llm.invoke(extraction_prompt)
    try:
        parsed = _json.loads(extraction.content)
        jd_text = parsed.get("jd", message_text)
        location = parsed.get("location", "Worldwide")
        top_n = int(parsed.get("top_n", 10))
    except Exception:
        # Fallback: treat entire message as JD, defaults
        jd_text = message_text
        location = "Worldwide"
        top_n = 10

    initial_state = {
        "original_jd": jd_text,
        "hr_location": location,
        "top_n": top_n,
        "job_profile": None,
        "raw_candidates": [],
        "final_top_10": [],
    }

    final_state = app.invoke(initial_state)

    # Format results as readable text
    candidates = final_state.get("final_top_10", [])
    if not candidates:
        return "No candidates found matching the given requirements."

    lines = [f"🏆 Top {len(candidates)} Candidates:\n"]
    for i, c in enumerate(candidates, 1):
        top_repo = c.top_repos[0]["name"] if c.top_repos else "N/A"
        lines.append(
            f"{i}. {c.name} | {c.company_name} | "
            f"GitHub: {c.github_username} | Score: {c.capability_score}/100 | "
            f"OSS Contributions: {c.oss_contributions} | Top Repo: {top_repo}\n"
            f"   Profile: {c.profile_url}"
        )
    return "\n".join(lines)