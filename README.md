# MoLv · Contract AI Risk Hub

**Multi-Role Enterprise Contract Intelligence & Verifiable Risk Control Platform**

> 📄 **[View Full Engineering Portfolio (8-Page Visual Case Study, PDF)](docs/Changbin_Wang_Portfolio.pdf)**

MoLv is a full-stack enterprise contract lifecycle platform engineered to move AI agents beyond fragile chat prototypes into auditable, verifiable engineering workflows. By pairing an explicit **8-state finite state machine (FSM)**, **triple version-locking**, **input-layer prompt-injection defense**, and a **deterministic rule engine** with structured-prompt LLM clause review, MoLv ensures every contract revision, approval receipt, SHA-256 document digest, and post-sign obligation remains traceable and tamper-evident.

---

## Key Engineering Highlights

- **Three-Layer Zero-Trust AI Risk Defense**
  1. **Defense 1 · Input Security Guard (`input_guard.py`)**: Scans uploaded DOCX/PDF files during document ingestion, filtering hidden text and flagging potential prompt-injection attempts while preserving raw artifacts.
  2. **Defense 2 · Deterministic Rule Engine (`rule_checker.py`)**: Rule-based scanner catching amount digit-vs-text mismatches, inverted date ranges, unfilled `[TBD]` placeholders, and statutory 20% deposit caps.
  3. **Defense 3 · Structured-Prompt Semantic LLM (`model_stream.py`, `legal_stream.py`)**: Streaming SSE agent pipeline using structured JSON prompts that instruct the model to avoid unsupported claims and cite relevant clauses and corporate policies.
- **8-State Lifecycle FSM & Triple Version-Locking (`workflow.py`)**
  - Strict role-isolated state transitions across **4 RBAC roles** (`Business Owner` → `Legal Reviewer` → `Approver` → `Fulfillment Lead`).
  - Freezes drafts at **Lock 1 (Legal Pass)**, **Lock 2 (Approval Receipt + 72h E-Sign Digest)**, and **Lock 3 (SHA-256 Digest Final)**—preventing "approve V1, sign V2" mismatches.
  - Any pre-sign edit automatically revokes active 72h e-sign links, bumps the version (`V2 → V3`), and forces full Legal + Approval re-signoff.
- **Pluggable Domain Skills & Policy Playbook Flywheel (`skills/*.json`, `contract_skills.py`, `company_policy.py`)**
  - Decouples legal domain knowledge from core code via hot-pluggable JSON skills (Technical Service, Labor, Procurement, Software License, NDA) and **12 corporate legal policies (51 active redlines)** indexed with **SQLite FTS5**.
  - One-click promotion of legal rewrites and gap fixes from the Risk Analytics dashboard directly back into active corporate rules.
- **OS-Level Secret Isolation, Local Ollama & Full EN/ZH Bilingual Sync**
  - Encrypts LLM API keys at rest via **Windows DPAPI** (`model_settings.py`) and supports **on-premise Ollama** models so confidential contracts never leave the intranet.
  - Reactive full-stack **English / Chinese** bilingual switching (`src/i18n.ts` + `X-MoLv-Locale` header) synchronizing UI, 51 corporate policy rules, and backend LLM output language.
- **Production-Grade Interactive Workspaces (`IntakeComposer.vue`, `ContractProgress.vue`, `FulfillmentDesk.vue`)**
  - **AI Split-Screen Drafting Studio**: Cursor×Claude-style split workspace with 4-step live execution progress, `AbortController`-backed real stop/retry, multi-task draft tabs, resizable warm-ivory A4 preview, and one-click `[TBD]` clause jump anchors.
  - **5-Stage Visual Approval Rail**: Logistics-style lifecycle tracker with real-time stage timestamps, expandable per-stage audit drawers, and an independent amber return-revision branch track.
  - **Fulfillment Tri-View Workspace**: Switchable **Task List**, **Clause-Anchored Gantt Timeline** (with dependency chains), and **Monthly Calendar** views paired with urgency quick-filters (`Due Today`, `Due in 7d`, `Overdue`, `AI Candidates`).

---

## Live English UI Showcase

### Legal 3-Tier Risk Console & Live A4 Clause Locator
Combines deterministic rule alerts, side-by-side redline diff (`Submitted Text` vs. `AI Suggested Redline`), and a centered warm-ivory A4 legal paper reader synchronized to the active clause.

![Legal Review Workbench](docs/images/shot_legal_case.jpg)

### Risk Analytics Dashboard & Policy Playbook Flywheel
Project-testing telemetry across 24 review rounds involving 14 contracts (`183` reviewed items): `100` deterministic rule hits across 4 categories, `51.9%` AI direct acceptance (`95/183`), `1.1%` legal rewrite rate (`2/183`), input-injection flagging, and an `80/100` Internal Risk Health Score, with one-click promotion of legal rewrites back into the Corporate Clause Library.

![Risk Analytics Dashboard](docs/images/shot_risk_analytics.jpg)

### Multi-Role Portal, AI Drafting, Corporate Clause Library & Commercial Approval

| Multi-Role RBAC Access Portal (EN / ZH) | AI Drafting & Zero-Trust Ingestion |
| :---: | :---: |
| ![Login Portal](docs/images/shot_login.jpg) | ![AI Drafting](docs/images/shot_drafting.jpg) |

| 4×3 Corporate Clause Library (12 Policies · 51 Rules) | Commercial Approval & Version-Locked Sign-Off |
| :---: | :---: |
| ![Corporate Clause Library](docs/images/shot_policy_library.jpg) | ![Commercial Approval](docs/images/shot_approval_case.jpg) |

### Fulfillment Tri-View Desk (List · Gantt Timeline · Monthly Calendar)
Tracks post-sign execution KPIs, urgency quick-filters (`Due Today`, `Due in 7d`, `Overdue`, `AI Candidates`, `Confirmed`), and clause-anchored Gantt timelines with dependency chains.

![Fulfillment Tri-View Gantt Timeline](docs/images/shot_fulfillment_desk.jpg)

---

## System Architecture

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ TIER 01 · CLIENT (Vue 3 · TypeScript · Vite)                               │
│ 4-Role Isolated Workspaces · A4 Clause Anchor · 72h E-Sign · EN/ZH Toggle  │
├────────────────────────────────────────────────────────────────────────────┤
│ TIER 02 · SERVICE (Python · FastAPI · Async SSE)                           │
│ Async Job Gateway · DOCX/PDF Parser · Clause Diff Engine · 8-State FSM     │
├────────────────────────────────────────────────────────────────────────────┤
│ TIER 03 · AI CORE (Zero-Trust 3-Layer Pipeline)                            │
│ input_guard.py  ─▶  contract_skills.py + FTS5  ─▶  rule_checker.py × LLM   │
├────────────────────────────────────────────────────────────────────────────┤
│ TIER 04 · MODELS (OpenAI-Compatible Hot-Swap Router)                       │
│ DeepSeek · OpenAI · Qwen · Kimi · Zhipu · OpenRouter · Local Ollama        │
├────────────────────────────────────────────────────────────────────────────┤
│ TIER 05 · STORAGE (SQLite + FTS5 · Versioned Evidence Repository)          │
│ Version Trees · Audit Metadata · Approval Receipts · SHA-256 Digests       │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### Prerequisites
- **Python 3.11+**
- **Node.js 18+**

### 1. Install Dependencies
```bash
# Backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

# Frontend
npm install
npm run build
```

### 2. Configure Environment (Optional)
Copy `.env.example` to `.env` or configure your model provider (DeepSeek / OpenAI / Qwen / Local Ollama) directly in the in-app Model Settings panel (API keys are encrypted at rest via Windows DPAPI).

### 3. Launch (Single-Command Co-Hosted Server)
```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Port 8765
```
Open `http://127.0.0.1:8765` in your browser and toggle **中 / EN** in the top-right corner at any time.

---

## Verification & Automated Tests

The repository includes dedicated verification scripts covering accounts, state transitions, return batches, deterministic rules, corporate policies, streaming resilience, and end-to-end agent flows:

```bash
# Frontend strict TypeScript & production build check
npm run build

# Backend verification suite
python verify.py
python verify_accounts.py
python verify_company_policy.py
python verify_return_batch.py
python verify_agent_flow.py
```

---

## Author & Project Attribution

**Changbin Wang** · China University of Petroleum (East China) · `terrywang2005@yeah.net`

*Solo Architect & Full-Stack Evolution — MoLv was independently architected and refactored from the earlier four-member Contract AI team project.*
