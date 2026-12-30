# 🫛 PieceByPeas · 豆在碗里

A personal meal tracking and nutrition analysis web app with bilingual (English / Chinese) support. Helps users log daily meals, understand dietary patterns, and receive personalized nutrition suggestions.

**Live Demo → [piecebypeas.onrender.com](https://piecebypeas.onrender.com)**

> ⚠️ Hosted on Render free tier — may take 30–50 seconds to wake up on first visit.

---

## Features

- **Meal Logging** — Record meals with type, time, food group coverage, and custom tags (Diet / Cheat / Balanced / Light)
- **Daily Log** — Browse meals by date; today's view shows meal cards with color-coded food group dots and real-time nutrition suggestions
- **History View** — Past days grouped by date, showing meal count and food group coverage rate
- **Nutrition Report** — Weekly / Monthly / Last 7 Days charts: stacked bar, radar, and donut via Chart.js
- **Edit & Delete** — Edit any logged meal; data pre-fills the add form via `sessionStorage`
- **User System** — Register, log in, edit profile (username, email, password) via sidebar dropdown + modal
- **AI Suggestions** — On-demand LLM suggestions that read meal names, not just ticked boxes; falls back to fixed template tips if the LLM is unavailable
- **Bilingual** — One-click English ↔ 中文 toggle; chart labels and date formats switch automatically

---

## Tech Stack

| Layer | Tech |
|---|---|
| Frontend | HTML / CSS / JavaScript (no framework) |
| Charts | Chart.js |
| Backend | Python + Flask |
| Auth | Flask session + salted scrypt password hashing (Werkzeug) |
| Database | SQLite (local) · PostgreSQL / Supabase (production) |
| AI | Any OpenAI-compatible LLM API (default: Gemini Flash-Lite) |
| Tests | pytest |
| Hosting | GitHub Pages (frontend) · Render (backend) |

---

## Project Structure

```
PieceByPeas/
├── index.html          # Home
├── login.html          # Login
├── register.html       # Sign up
├── add.html            # Add / edit meal
├── log.html            # Daily log + history
├── report.html         # Nutrition report
├── navbar.js           # Sidebar component (IIFE, auto-injected)
├── i18n.js             # Bilingual translation module
├── script.js           # Page logic
├── style.css           # Global styles
├── Bea.png             # Mascot
└── backend/
    ├── app.py
    ├── database.py
    ├── suggestions.py      # Template baseline + LLM version
    ├── requirements.txt
    ├── tests/
    ├── eval/               # Template vs AI evaluation
    └── routes/
        ├── auth.py     # Register / login / logout / profile
        └── meals.py    # Meal CRUD + AI suggestion endpoint
```

---

## Template vs AI: a small evaluation

The original suggestions were a fixed template: check which food groups were not ticked, show one preset tip for each. I kept it as the baseline and as the fallback, then added an LLM version (`POST /api/meals/ai-suggestion`).

**Setup.** 13 hand-written cases (8 English, 5 Chinese) of three kinds: ticked boxes match the meal, boxes are incomplete (the meal name shows more than was ticked), and the meal name mentions a dietary restriction. Each case is labelled with the food groups that are really missing. "Snacks" is not scored for either version, because skipping snacks is not a nutrition gap.

<!-- eval:start -->
| Metric | Template | AI |
|---|---|---|
| Cases completed | 13/13 | 13/13 |
| Exact match on missing groups | 8/13 | 8/13 |
| – boxes accurate | 5/5 | 4/5 |
| – boxes incomplete | 0/5 | 1/5 |
| – dietary restriction | 3/3 | 3/3 |
| Precision | 62% | 84% |
| Recall | 100% | 89% |
| Suggestions breaking a restriction | 3/3 | 0/3 |
<!-- eval:end -->

<!-- ratings:start -->
Usefulness rating (1–5, one rater, 13 cases, A/B order shuffled): template **3.1**, AI **4.2**. AI preferred in 12, tied in 1. Not fully blind: the template repeats its sentences, so it can be recognized.
<!-- ratings:end -->

**Limits.** The set is small, and one person wrote and labelled it. The incomplete-box and restriction cases target known weaknesses of the template, so the totals show where the two versions differ, not how often that happens for real users. Restriction checks use keyword matching. The same person also wrote the prompt. The LLM can answer differently on each run.

Reproduce it from `backend/`: `python eval/run_eval.py`

---

## Local Development

```bash
git clone https://github.com/Elaine-Zeng2025/PieceByPeas.git
cd PieceByPeas/backend
pip install -r requirements.txt
cp .env.example .env      # add LLM_API_KEY to enable AI suggestions
python app.py
```

Visit **http://localhost:5000/login.html**

Run the tests with `pip install -r requirements-dev.txt` and `python -m pytest`.

Uses SQLite locally — no database setup needed. A `meals.db` file is created automatically on first run.

---

## Design

Warm green + cream palette with orange accents. Fonts: **IM Fell DW Pica SC** (logo) + **Nunito** (body). Mascot **Bea** — a hand-drawn green pea with a chef's hat — sits on the top edge of each page's content card. Sidebar on desktop, bottom navigation bar on mobile.

---

## License

MIT
