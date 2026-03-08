from typing import List, Optional, TypedDict
from pydantic import BaseModel, Field

class JobProfile(BaseModel):
    role_titles: List[str] = Field(description="Primary title and equivalent roles")
    mandatory_skills: List[str] = Field(description="Required hard skills")
    min_experience: int = Field(description="Minimum years of experience")
    location: str = Field(description="Target country or city.")

class Candidate(BaseModel):
    name: str
    company_name: str
    github_username: str
    profile_url: str
    capability_score: float = 0.0          # normalized 0-100
    top_repos: List[dict] = Field(default_factory=list)
    oss_contributions: int = 0

class WorkflowState(TypedDict):
    original_jd: str
    hr_location: str
    top_n: int
    job_profile: Optional[JobProfile]
    raw_candidates: List[Candidate]
    final_top_10: List[Candidate]