import json
import random
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st

from jira_generator import generate_release_batch
from stackelberg_engine import (
    architect_best_response,
    pm_leader_optimization,
    transition_markov_state,
)

st.set_page_config(page_title="Stackelberg Release Governance", layout="wide")
st.title("Stackelberg Markov Game: Release Governance Simulator")
st.caption("Interactive Decision-Support Prototype | PM (Leader) vs. Enterprise Architect (Follower)")

# Initialize persistent session state
if "system_health" not in st.session_state:
    st.session_state.system_health = 80.0
if "release_num" not in st.session_state:
    st.session_state.release_num = 1
if "batch" not in st.session_state:
    st.session_state.batch = generate_release_batch(1, num_tasks=12, seed=42)
if "triage_result" not in st.session_state:
    st.session_state.triage_result = None

# Sidebar controls
with st.sidebar:
    st.header("Environment State (S_t)")
    st.metric("Current Architecture Health", f"{st.session_state.system_health:.1f} / 100")
    st.write(f"**Active Release:** `{st.session_state.batch['release_id']}`")
    max_arch_reviews = st.slider("Architect Review Bandwidth (tasks/sprint)", 1, 5, 2)
    mitigation_budget = st.slider("PM Mitigation Budget (tasks/sprint)", 0, 4, 2)

    if st.button("Generate Next Jira Release Batch"):
        st.session_state.release_num += 1
        st.session_state.batch = generate_release_batch(st.session_state.release_num, num_tasks=12)
        st.session_state.triage_result = None
        st.rerun()

    if st.button("Reset Environment (Health = 80)"):
        st.session_state.system_health = 80.0
        st.session_state.release_num = 1
        st.session_state.batch = generate_release_batch(1, num_tasks=12, seed=42)
        st.session_state.triage_result = None
        st.rerun()

tab1, tab2, tab3 = st.tabs([
    "1. PM View (Leader Packaging)",
    "2. Architect & PM Sign-Off UI",
    "3. 30-Release Research Simulation"
])

# --- TAB 1: PM LEADER VIEW ---
with tab1:
    st.subheader("Candidate Jira Backlog & Leader Strategy")
    df_tasks = pd.DataFrame(st.session_state.batch["candidate_tasks"])
    st.dataframe(df_tasks, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Run Stackelberg Leader Optimization (Auto-Package)", type="primary"):
            res = pm_leader_optimization(
                st.session_state.batch["candidate_tasks"],
                st.session_state.system_health,
                sprint_capacity=st.session_state.batch["sprint_capacity"],
                mitigation_budget=mitigation_budget,
                max_arch_reviews=max_arch_reviews,
            )
            st.session_state.triage_result = res

    if st.session_state.triage_result:
        res = st.session_state.triage_result
        st.success(f"Optimal PM Strategy Selected: **{res['chosen_strategy']}** | PM Utility: `{res['pm_payoff']}` | Architect Utility: `{res['arch_payoff']}`")
        st.info("Switch to **Tab 2 (Architect & PM Sign-Off UI)** to review manual queues and finalize the Release JSON.")

# --- TAB 2: ARCHITECT & PM SIGN-OFF UI ---
with tab2:
    if not st.session_state.triage_result:
        st.warning("Run the Stackelberg optimization in Tab 1 first to populate the approval queues.")
    else:
        decisions = st.session_state.triage_result["decisions"]
        total_selected = len(st.session_state.triage_result["selected_tasks"])
        auto_pct = (len(decisions["auto_approved"]) / max(1, total_selected)) * 100

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Auto-Approved (Policy-as-Code)", len(decisions["auto_approved"]), f"{auto_pct:.0f}% automated")
        m2.metric("Needs PM Sign-Off", len(decisions["pm_signoff_required"]))
        m3.metric("Needs Architect Sign-Off", len(decisions["arch_signoff_required"]))
        m4.metric("Deferred by Architect", len(decisions["deferred_to_next_release"]))

        st.markdown("### Auto-Approved Tasks (No Manual Action Needed)")
        if decisions["auto_approved"]:
            st.dataframe(pd.DataFrame(decisions["auto_approved"]), use_container_width=True)

        final_approved = list(decisions["auto_approved"])

        st.markdown("### Manual Approval Queues (Human-in-the-Loop)")
        c_pm, c_arch = st.columns(2)

        with c_pm:
            st.markdown("**Project Manager Sign-Off Queue**")
            for t in decisions["pm_signoff_required"]:
                if st.checkbox(f"Approve {t['task_id']}: {t['title']} (Val: {t['business_value']}, Risk: {t['arch_risk']})", value=True, key=f"pm_{t['task_id']}"):
                    final_approved.append(t)

        with c_arch:
            st.markdown("**Enterprise Architect Sign-Off Queue**")
            for t in decisions["arch_signoff_required"]:
                mit_label = "Mitigated" if t["has_mitigation"] else "Unmitigated"
                if st.checkbox(f"Approve {t['task_id']}: {t['title']} (Risk: {t['arch_risk']} | {mit_label})", value=True, key=f"arch_{t['task_id']}"):
                    final_approved.append(t)

        st.divider()
        if st.button("Finalize Release & Update System State", type="primary"):
            new_health, incident = transition_markov_state(final_approved, st.session_state.system_health)
            st.session_state.system_health = new_health
            if incident:
                st.error(f"Stochastic Incident Occurred! System Health adjusted to {new_health}/100.")
            else:
                st.success(f"Release Deployed Cleanly! New System Health: {new_health}/100.")

            export_payload = {
                "release_id": st.session_state.batch["release_id"],
                "state_after": new_health,
                "incident_triggered": incident,
                "auto_approved_ids": [t["task_id"] for t in decisions["auto_approved"]],
                "final_approved_tasks": final_approved,
                "deferred_ids": [t["task_id"] for t in decisions["deferred_to_next_release"]],
            }
            st.download_button(
                label="Download Approved Tasks JSON (Input for Architecture Tool)",
                data=json.dumps(export_payload, indent=2),
                file_name=f"{st.session_state.batch['release_id']}_approved.json",
                mime="application/json",
            )

# --- TAB 3: 30-RELEASE EXPERIMENT ---
with tab3:
    st.subheader("Multi-Release Experiment: Stackelberg vs. Rigid vs. Uncoordinated Agile")
    num_releases = st.slider("Number of Simulated Releases", 10, 50, 30)

    if st.button("Run Comparative Simulation"):
        modes = ["Stackelberg Governance", "Rigid Governance", "Uncoordinated Agile"]
        history = {m: {"health": [], "auto_rate": [], "cum_value": []} for m in modes}

        for mode in modes:
            rng = random.Random(100)
            health = 80.0
            cum_val = 0.0

            for r in range(1, num_releases + 1):
                batch = generate_release_batch(r, num_tasks=12, seed=42)
                tasks = batch["candidate_tasks"]

                if mode == "Stackelberg Governance":
                    res = pm_leader_optimization(tasks, health, max_arch_reviews=max_arch_reviews)
                    decs = res["decisions"]
                elif mode == "Rigid Governance":
                    # Baseline 1: Architect manually reviews everything with risk >= 2
                    selected = tasks[:6]
                    decs = {"auto_approved": [], "pm_signoff_required": [], "arch_signoff_required": [], "deferred_to_next_release": []}
                    for t in selected:
                        if t["arch_risk"] < 2:
                            decs["auto_approved"].append(t)
                        elif len(decs["arch_signoff_required"]) < max_arch_reviews:
                            decs["arch_signoff_required"].append(t)
                        else:
                            decs["deferred_to_next_release"].append(t)
                else:
                    # Baseline 2: Uncoordinated Agile (PM pushes max value without mitigation)
                    selected = sorted(tasks, key=lambda x: x["business_value"], reverse=True)[:7]
                    decs, _ = architect_best_response(selected, health, max_arch_reviews=max_arch_reviews)

                approved = decs["auto_approved"] + decs["pm_signoff_required"] + decs["arch_signoff_required"]
                total_sel = max(1, len(approved) + len(decs["deferred_to_next_release"]))
                auto_rate = (len(decs["auto_approved"]) / total_sel) * 100
                cum_val += sum(t["business_value"] for t in approved)
                health, _ = transition_markov_state(approved, health, rng=rng)

                history[mode]["health"].append(health)
                history[mode]["auto_rate"].append(auto_rate)
                history[mode]["cum_value"].append(cum_val)

        fig, axes = plt.subplots(1, 3, figsize=(15, 4))
        releases_x = list(range(1, num_releases + 1))

        for mode in modes:
            axes[0].plot(releases_x, history[mode]["health"], label=mode, linewidth=2)
            axes[1].plot(releases_x, history[mode]["cum_value"], label=mode, linewidth=2)

        axes[0].set_title("Architecture Health (S_t)")
        axes[0].set_xlabel("Release")
        axes[0].set_ylim(0, 105)
        axes[0].legend()

        axes[1].set_title("Cumulative Delivered Business Value")
        axes[1].set_xlabel("Release")
        axes[1].legend()

        avg_auto = [sum(history[m]["auto_rate"]) / num_releases for m in modes]
        axes[2].bar(modes, avg_auto, color=["#2E7D32", "#757575", "#D84315"])
        axes[2].set_title("Avg. Auto-Approval Rate (%)")
        axes[2].set_ylim(0, 100)
        axes[2].tick_params(axis="x", rotation=15)

        plt.tight_layout()
        st.pyplot(fig)
