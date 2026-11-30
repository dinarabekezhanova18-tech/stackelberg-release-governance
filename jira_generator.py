import random
from dataclasses import dataclass, asdict
from typing import List, Dict, Any

TASK_PROFILES = {
    "backlog": {"weight": 0.35, "val": (4, 8), "risk": (1, 4), "effort": (2, 5), "title": "Feature enhancement"},
    "bug": {"weight": 0.20, "val": (3, 7), "risk": (1, 5), "effort": (1, 4), "title": "Production defect fix"},
    "urgent_mgmt": {"weight": 0.15, "val": (8, 10), "risk": (5, 9), "effort": (2, 6), "title": "Executive priority request"},
    "arch_enabler": {"weight": 0.10, "val": (5, 8), "risk": (7, 10), "effort": (4, 8), "title": "API / Schema evolution"},
    "tech_debt": {"weight": 0.10, "val": (1, 3), "risk": (-5, -2), "effort": (2, 5), "title": "Core refactoring & debt paydown"},
    "compliance_sec": {"weight": 0.05, "val": (6, 9), "risk": (6, 8), "effort": (3, 6), "title": "Security & audit compliance"},
    "infra_automation": {"weight": 0.05, "val": (2, 5), "risk": (-3, -1), "effort": (2, 4), "title": "CI/CD policy-as-code guardrail"},
}

@dataclass
class JiraTask:
    task_id: str
    title: str
    type: str
    business_value: int
    arch_risk: int
    effort_points: int
    has_mitigation: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

def generate_release_batch(release_num: int, num_tasks: int = 12, seed: int = None) -> Dict[str, Any]:
    if seed is not None:
        random.seed(seed + release_num)

    types = list(TASK_PROFILES.keys())
    weights = [TASK_PROFILES[t]["weight"] for t in types]
    tasks: List[Dict[str, Any]] = []

    for i in range(1, num_tasks + 1):
        t_type = random.choices(types, weights=weights, k=1)[0]
        prof = TASK_PROFILES[t_type]
        risk = random.randint(*prof["risk"])
        # Low-risk tasks often come with standard unit tests; high-risk ones rarely do by default
        default_mitigation = True if risk <= 2 else (random.random() < 0.20)

        task = JiraTask(
            task_id=f"PROJ-{release_num * 100 + i}",
            title=f"{prof['title']} #{i}",
            type=t_type,
            business_value=random.randint(*prof["val"]),
            arch_risk=risk,
            effort_points=random.randint(*prof["effort"]),
            has_mitigation=default_mitigation,
        )
        tasks.append(task.to_dict())

    return {
        "release_id": f"REL-2026-{release_num:02d}",
        "sprint_capacity": 35,
        "candidate_tasks": tasks,
    }
