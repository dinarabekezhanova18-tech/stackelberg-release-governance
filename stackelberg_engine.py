import copy
import random
from typing import List, Dict, Any, Tuple

def architect_best_response(
    selected_tasks: List[Dict[str, Any]],
    system_health: float,
    max_arch_reviews: int = 2
) -> Tuple[Dict[str, List[Dict[str, Any]]], float]:
    """
    Follower (Architect) observes PM's release package and system_health,
    routing tasks into Auto-Approved, PM Sign-off, Architect Sign-off, or Deferred.
    """
    # Dynamic auto-approval threshold based on current state S_t
    if system_health >= 75:
        theta_auto = 3
    elif system_health >= 55:
        theta_auto = 2
    else:
        theta_auto = 1

    decisions = {
        "auto_approved": [],
        "pm_signoff_required": [],
        "arch_signoff_required": [],
        "deferred_to_next_release": [],
    }

    # Sort high-risk tasks by urgency/value so Architect prioritizes critical compliance/business items
    high_risk_queue = []

    for task in selected_tasks:
        risk = task["arch_risk"]
        mitigated = task["has_mitigation"]
        effective_risk = risk - 2 if mitigated else risk

        if effective_risk <= theta_auto:
            decisions["auto_approved"].append(task)
        elif effective_risk <= 5 and system_health >= 60:
            decisions["pm_signoff_required"].append(task)
        else:
            high_risk_queue.append(task)

    # Architect allocates limited manual review bandwidth
    high_risk_queue.sort(key=lambda x: (x["type"] == "compliance_sec", x["business_value"]), reverse=True)
    for idx, task in enumerate(high_risk_queue):
        if idx < max_arch_reviews or task["type"] == "compliance_sec":
            decisions["arch_signoff_required"].append(task)
        else:
            decisions["deferred_to_next_release"].append(task)

    # Calculate Architect expected payoff
    approved_all = decisions["auto_approved"] + decisions["pm_signoff_required"] + decisions["arch_signoff_required"]
    residual_risk = sum(max(0, (t["arch_risk"] - (2 if t["has_mitigation"] else 0))) for t in approved_all)
    review_fatigue = len(decisions["arch_signoff_required"]) * 2.5
    arch_payoff = system_health - (residual_risk * 1.5) - review_fatigue

    return decisions, arch_payoff


def pm_leader_optimization(
    candidate_tasks: List[Dict[str, Any]],
    system_health: float,
    sprint_capacity: int = 35,
    mitigation_budget: int = 2,
    max_arch_reviews: int = 2
) -> Dict[str, Any]:
    """
    Leader (PM) tests 3 strategic packaging policies, anticipates the Architect's
    Follower response for each, and selects the strategy maximizing PM utility.
    """
    strategies = ["aggressive_velocity", "balanced_stackelberg", "conservative_health"]
    best_outcome = None
    best_pm_payoff = -1e9

    for strat in strategies:
        tasks_pool = copy.deepcopy(candidate_tasks)

        # Sort tasks according to PM strategy
        if strat == "aggressive_velocity":
            tasks_pool.sort(key=lambda t: (t["type"] in ["urgent_mgmt", "compliance_sec"], t["business_value"]), reverse=True)
        elif strat == "balanced_stackelberg":
            # Anticipates Architect: prioritizes value/effort + includes tech_debt when health < 80
            tasks_pool.sort(
                key=lambda t: (
                    t["type"] in ["urgent_mgmt", "compliance_sec"],
                    t["type"] == "tech_debt" and system_health < 80,
                    t["business_value"] / max(1, t["effort_points"])
                ),
                reverse=True
            )
        else:  # conservative_health
            tasks_pool.sort(key=lambda t: (t["type"] in ["compliance_sec", "tech_debt", "infra_automation"], -t["arch_risk"]), reverse=True)

        # Pack release within sprint capacity
        selected = []
        used_points = 0
        for t in tasks_pool:
            if used_points + t["effort_points"] <= sprint_capacity:
                selected.append(t)
                used_points += t["effort_points"]

        # PM allocates mitigation budget (e.g., adding tests/ADR) to high-risk items
        mitigations_used = 0
        if strat in ["balanced_stackelberg", "conservative_health"]:
            for t in sorted(selected, key=lambda x: x["arch_risk"], reverse=True):
                if t["arch_risk"] >= 5 and not t["has_mitigation"] and mitigations_used < mitigation_budget:
                    t["has_mitigation"] = True
                    mitigations_used += 1

        # Simulate Architect's Follower response
        decisions, arch_payoff = architect_best_response(selected, system_health, max_arch_reviews)

        # Compute PM Payoff: Auto-approved gives 100% value; manual sign-offs lose 15% to review delay
        val_auto = sum(t["business_value"] for t in decisions["auto_approved"])
        val_manual = 0.85 * sum(t["business_value"] for t in (decisions["pm_signoff_required"] + decisions["arch_signoff_required"]))
        defer_penalty = 3.0 * len(decisions["deferred_to_next_release"])
        mitigation_cost = 1.0 * mitigations_used

        pm_payoff = val_auto + val_manual - defer_penalty - mitigation_cost

        if pm_payoff > best_pm_payoff:
            best_pm_payoff = pm_payoff
            best_outcome = {
                "chosen_strategy": strat,
                "pm_payoff": round(pm_payoff, 2),
                "arch_payoff": round(arch_payoff, 2),
                "selected_tasks": selected,
                "decisions": decisions,
            }

    return best_outcome


def transition_markov_state(
    approved_tasks: List[Dict[str, Any]],
    current_health: float,
    rng: random.Random = None
) -> Tuple[float, bool]:
    """
    Stochastic Markov transition S_t -> S_{t+1} based on deployed tasks and random incident shock.
    """
    rand = rng if rng is not None else random
    health_delta = 0.0
    unmitigated_risk = 0.0

    for t in approved_tasks:
        risk = t["arch_risk"]
        if risk < 0:
            # Tech debt / automation improves architecture health
            health_delta += abs(risk) * 1.2
        elif risk > 3:
            if t["has_mitigation"]:
                health_delta -= (risk - 3) * 0.4
            else:
                health_delta -= (risk - 2) * 1.0
                unmitigated_risk += risk

    # Stochastic production incident check (Markov uncertainty)
    incident_prob = min(0.45, unmitigated_risk * 0.025)
    incident_occurred = rand.random() < incident_prob
    if incident_occurred:
        health_delta -= 12.0

    next_health = max(0.0, min(100.0, round(current_health + health_delta, 1)))
    return next_health, incident_occurred
