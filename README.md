# Maintenance Copilot for Manufacturing Technicians

A technician types a fault code or describes a problem with a motor drive (VFD), or takes a
photo of the drive's display. The app answers with the **safety checks first**, then the
**repair steps**, then the **manual pages** they came from. Every line is copied word for word
from the equipment manual. Nothing is made up: lines that cannot be found in the manual are
removed before the answer is shown.

Loaded manuals: **ABB ACS355** (User's Manual) and **Danfoss VLT Micro Drive FC 51**
(Operating Guide).

> This is a portfolio project. It quotes manuals; it does not replace a qualified
> electrician or your site's lockout/tagout procedure.

## What an answer looks like

```
FAULT: Fault 0004: SHORT CIRC (2340) 0305 bit 3

SAFETY CHECKS (do these first)
  1. <warning copied word for word from the manual>      (ABB p.18)
  2. <warning copied word for word from the manual>      (ABB p.18)

STEPS
  1. Possible cause: <cause from the fault table>
     Do: <action from the same table row>                (ABB p.360)
  2. ...

SOURCES
  - ABB ACS355 User's Manual, PDF page 18: Electrical safety
  - ABB ACS355 User's Manual, PDF page 360: Fault 0004: SHORT CIRC (2340) 0305 bit 3
```

If the manuals do not cover the question, the app says so and tells the technician to ask a
supervisor. (The real manual text is left out of this README on purpose: see
[Manuals](#manuals-and-copyright).)

## The website

The app is a small multi-page website made with Streamlit, in black and white, and it also
works on a phone screen.

| Page | What is on it |
|---|---|
| **Home** | what the app does, and the project's numbers (read from its data and result files) |
| **About** | the problem, how it works, manuals covered, results, limitations, future work |
| **Login** | sign in, sign up, or continue as a guest |
| **Dashboard** | ask a question or add a photo; safety checks, repair steps and sources as cards; recent searches |

**Accounts.** Passwords are stored only as bcrypt hashes in `config.yaml`, and the key that
signs the "stay logged in" cookie is in `.streamlit/secrets.toml`. Both are in `.gitignore`
and are created on your computer by the first sign up. After 5 wrong passwords a username
is locked for 5 minutes. Guests get the same answers; they lose their visit on a page refresh.

## How it works

```mermaid
flowchart LR
    photo[Photo of display or label] -->|Gemini reads code and model only| box
    box[Question box<br/>technician checks it] --> search
    search[Search<br/>exact code + keyword + meaning] --> check1{Good match?}
    check1 -->|no| sup[No good match:<br/>ask your supervisor]
    check1 -->|yes| llm[LLM picks and orders quotes<br/>from 5 sections + safety sections]
    llm --> verify[Word-for-word check<br/>remove any line not in the manual]
    verify --> app[Answer: safety, steps, pages]
```

1. **Ingest** ([ingest.py](ingest.py)). PyMuPDF reads each PDF. Fault tables are read row by
   row, so every fault code becomes its own section with its causes and actions. Other text is
   split at headings. Each section keeps its manual name, chapter, title and PDF page.
   Result: 910 sections, 153 of them fault codes.
2. **Search** ([search.py](search.py)). Four methods were built and compared:
   - *keyword*: BM25, good for exact words and numbers.
   - *embedding*: `BAAI/bge-small-en-v1.5` vectors in Chroma, good for meaning.
   - *hybrid*: both lists merged with Reciprocal Rank Fusion.
   - *improved* (used by the app): hybrid, plus an exact fault-code lookup, a filter for the
     drive named in the question, a small shop-floor glossary (`slowing down` becomes
     `deceleration`), and a lower rank for long parameter lists.
3. **Answer** ([answer.py](answer.py)). The LLM gets the top 5 sections and the manual's
   general safety sections. It must answer in a fixed JSON format, using only quotes.
4. **App** ([app.py](app.py), [views/](views)). The website above. The Dashboard has a drive
   picker, example questions, photo input and the source text behind every answer. Without an
   API key it still works in search-only mode.
5. **Photo** ([photo.py](photo.py)). Gemini reads the display text, fault code, drive model
   and labelled parts. It gives no advice. What it read is put in the question box, and the
   technician checks it before asking.

### Safety rules, enforced in code

The prompt asks the LLM to follow the rules, but the code does not trust it:

- **Word-for-word check.** Every safety check, cause and action is searched for in the
  section the LLM says it came from. Anything not found is removed and counted. Only case,
  spacing, line breaks and table separators are ignored; the words must match exactly.
- **Pages come from our data**, never from the LLM.
- **Same table row.** In fault tables, a cause and an action are shown together only if they
  are on the same row of the manual.
- **Four "no good match" checks**, each of which stops the answer:
  1. the fault code is in no loaded manual;
  2. the closest section is not similar enough in meaning (below 0.65);
  3. the LLM says the sections do not answer the question;
  4. nothing that answers the question survived the word-for-word check.
- **Errors** (no internet, free-tier limit) show a message instead of a broken answer.
- **Photos never ask by themselves.** A misread code would give the steps for the wrong
  fault, so the technician confirms the question first.

## Results

### Search: is the right manual section in the results?

50 test questions: 20 fault codes, 18 symptoms in shop-floor words, 12 procedures.
A result is right if it has the expected manual, page and fault code
([results/retrieval.md](results/retrieval.md), made by [evaluate.py](evaluate.py)).

| Method | Top-1 | Top-3 | Code top-3 | Symptom top-3 | Procedure top-3 |
|---|---|---|---|---|---|
| keyword (BM25) | 48% | 70% | 90% | 33% | 92% |
| embedding | 40% | 56% | 50% | 44% | 83% |
| hybrid (RRF) | 56% | 64% | 65% | 39% | 100% |
| **improved** | **80%** | **96%** | **100%** | **89%** | **100%** |

What made the difference:
- Embeddings alone are weak on fault codes (50% top-3): a number like 0004 carries almost no
  meaning for them. The exact code lookup fixed all code questions.
- Keyword search is weak on symptoms: a technician says "slowing down", the manual says
  "deceleration". The glossary and the embeddings help here.

**Read these numbers with care:** the glossary and the other improvements were made after
looking at the questions the earlier methods got wrong, using the same 50 questions. So the
*improved* score is optimistic. The test questions are also not yet checked by hand against
the PDFs (see [Limitations](#limitations)).

### Full answers: search + LLM + word-for-word check

[evaluate_answers.py](evaluate_answers.py) sends all 50 test questions through the whole
pipeline with Gemini (`gemini-3.5-flash-lite`, free tier), plus 11 questions the manuals cannot
answer ([eval_negative.json](eval_negative.json)). All results:
[results/answers.md](results/answers.md).

| Type | Questions | Answered | Right section | Wrong section | Said "no match" |
|---|---|---|---|---|---|
| code | 20 | 100% | 100% | 0% | 0% |
| symptom | 18 | 100% | 94% | 6% | 0% |
| procedure | 12 | 100% | 92% | 8% | 0% |
| **all** | **50** | **100%** | **96%** | **4%** | **0%** |

- **49 of 50 answers started with safety checks** copied from the manual. The one without
  was "what do the red and green LEDs mean", a look-only question; the app then says that no
  safety text was found and to ask a supervisor.
- **11 of 11 questions the manuals cannot answer correctly got "no good match"**: unknown
  codes, other machines (conveyor, PLC, hydraulic pump, robot, forklift) and drives that are
  not loaded. The hardest was "Siemens G120 fault 0004": the ABB manual also has a fault 0004,
  so the search found it, but the LLM check saw that the question is about another drive.
- **Lines removed by the word-for-word check: 0 of 377** in this run; Gemini copied exactly.
  The check did remove lines during development (see below), so it stays.
- About 2 seconds per answer.

The 2 misses:
- Q23 "ABB drive is too hot inside and the cooling fan is not spinning". Answered with the
  cooling fan replacement steps instead of fault 0003 DEV OVERTEMP. Useful, but counted as
  wrong.
- Q47 "safe torque off fault tracing". Answered from fault 0044 SAFE TORQUE OFF instead of
  the STO appendix (page 429), although that appendix was the first search result. Still
  related, but counted as wrong.

**Top 3 or top 5 sections?** With the top 3 search results, Q22 ("trips when the motor is
slowing down") and Q32 ("one of the three incoming phases is missing") failed: the right
section was 5th in the search results, so the LLM never saw it. Giving the LLM the top 5
fixed both and raised right sections from 94% to 96%
([top-3 run](results/answers_top3.md)). Q23 went the other way. The LLM gives slightly
different answers on each run, so a change of one or two questions is partly chance.

**What the first full run found.** The first run ([results/answers_first_run.md](results/answers_first_run.md))
had 84% right sections, and only 50% for procedure questions. Two bugs caused this:
1. **Safety questions** ("how long should I wait after disconnecting power?"). The LLM
   correctly answered with safety checks only, but check 4 needed at least one repair step,
   so the app said "no match". Now an answer can be safety checks only, and a line the LLM
   lists twice is shown once.
2. **Questions that are not about a problem** ("how often does the drive need
   maintenance?"). The prompt only talked about the technician's *problem*, so the LLM said
   the sections did not match. The prompt now also covers procedures and questions about the
   drive. Testing that fix showed one more bug: the LLM copied the table row "Replacement of
   the cooling fan (frame sizes R1...R4) | Every three years" with a ":" instead of the "|".
   The words were right, but the check removed all 6 maintenance intervals. The check now
   ignores table separators (only the separators; the words must still match).

After these fixes, right sections went from 84% to 94% (top 3), then 96% with top 5. The same warning applies: these fixes
were made after looking at the failures on these same questions.

### Photo input

Tested on 4 drawn test photos made by [make_test_photos.py](make_test_photos.py) (tilted,
blurred and noisy, but drawings, not real photos):

| Photo | What Gemini read | Result |
|---|---|---|
| ABB display `F0004 SHORT CIRC` with rating label | code 0004, fault, ABB ACS355 | right question |
| Danfoss display `AL 14 Ground fault` with label | code 14, alarm, Danfoss FC 51 | right question and answer |
| Terminal block U2, V2, W2, BRK+, BRK- | 5 terminals, no code | parts listed, technician adds the problem |
| Cafeteria menu | not a drive | "No drive display or label could be read" |

## Limitations

- **Only two manuals.** A PowerFlex 525 entry is ready in [manuals.json](manuals.json), but
  the PDF could not be downloaded automatically (the site blocks scripts).
- **The Danfoss guide lists causes but no repair actions** for its alarms. For those, the app
  shows the cause and says the manual gives no repair steps, so ask a supervisor.
- **The test questions are not verified by hand yet**, and the improvements were tuned on the
  same questions. A fair score needs new questions that were not used for tuning.
- **Page numbers are PDF page numbers** (what a PDF viewer shows), not the numbers printed on
  the pages.
- **Some PDF text is slightly damaged**, for example a missing space in "Micro DriveFC 51".
  Quotes are shown as they come out of the PDF.
- **The LLM picks and orders the lines.** It cannot add text, but it can leave out a useful
  line or order the causes differently each time. The same-row check only works for fault
  tables, not for steps from normal text.
- **Some "no good match" decisions depend on the LLM.** "Siemens G120 fault 0004" was stopped
  by the LLM (check 3), not by code. An LLM can decide differently on another run, so this is
  less certain than the code checks.
- **Photos were tested only on drawings.** Real displays (small LED digits, glare, angle) and
  the camera input are not tested yet.
- **Gemini free tier:** Google may use what is sent (questions, manual text, photos) to improve
  its products, and there is a limit on requests per minute. Do not send confidential
  information. A paid key or `LLM_PROVIDER=claude` avoids this.
- **The website is for your own computer or a trusted network.** Anyone who can open it can
  sign up or use it as a guest, and so use your API key's request limit. The wrong-password
  lock is kept in memory (a restart clears it), and someone who knows a username can lock it
  for 5 minutes on purpose.
- **Without an API key, a wrong drive brand is not caught:** "Siemens G120 fault 0004" shows
  the ABB section for fault 0004.
- **English only.**

## Run it yourself

You need Python 3.13 and Windows PowerShell (other systems work with the usual changes).

1. Install:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Download the manuals from the makers' websites into `data\manuals\`. The links and file
   names are in [manuals.json](manuals.json) (`acs355.pdf`, `fc51.pdf`).
3. Read the manuals into sections (about 4 minutes):
   ```powershell
   python ingest.py
   ```
4. Get a free Gemini key at [Google AI Studio](https://aistudio.google.com), copy
   `.env.example` to `.env` and put the key there. Check it:
   ```powershell
   python check_key.py
   ```
5. Start the app and open http://localhost:8501:
   ```powershell
   streamlit run app.py
   ```
6. Click **Start diagnosing**, then **Sign up** to make an account, or **Continue as guest**.

The first search downloads a small embedding model and builds the search index once.

Other commands:

| Command | What it does |
|---|---|
| `python answer.py "ACS355 fault 0004"` | answer one question in the terminal |
| `python answer.py --dry-run "..."` | show the sections the LLM would get, without calling it |
| `python photo.py test_photos\abb_fault_0004.jpg` | read one photo |
| `python show_section.py 0004` | print the sections for a fault code |
| `python check_questions.py 22` | show the expected answer of test question 22, to check it in the PDF |
| `python evaluate.py` | score the four search methods |
| `python evaluate_answers.py` | score the full answers (calls the LLM about 60 times) |
| `python add_user.py` | add a login account in the terminal (`--remove NAME` deletes one) |

Tests (no API key needed, they use fake search results and a fake LLM):

```powershell
python test_ingest.py
python test_search.py
python test_answer.py
python test_photo.py
python test_login.py
```

## Project files

| File | Purpose |
|---|---|
| `manuals.json` | the manuals: file, name, aliases, safety sections, fault-table layout |
| `ingest.py` | PDFs to sections (`data/sections.jsonl`) |
| `search.py` | keyword, embedding, hybrid and improved search |
| `glossary.json` | shop-floor words and the words the manuals use |
| `answer.py` | sections + LLM + word-for-word check = answer |
| `photo.py` | read a fault code, drive model and parts from a photo |
| `app.py` | starts the website and lists its pages |
| `views/` | one file per page: home, about, login, dashboard |
| `utils/` | shared helpers: style, page numbers, accounts, login, wrong-password lock |
| `assets/` | the style sheet and the drive picture |
| `add_user.py`, `config.example.yaml` | login accounts |
| `profile.json` | name and links shown on the About page |
| `eval_questions.json` | 50 test questions with the right manual page |
| `eval_negative.json` | 11 questions the manuals cannot answer |
| `evaluate.py`, `evaluate_answers.py` | scoring scripts, results in `results/` |
| `test_*.py` | tests |

## Manuals and copyright

The manuals belong to ABB and Danfoss. They are not in this repository, and neither is any
text taken from them: `data/` (PDFs, sections, search index, answer logs) and `.env`
(API keys) are in `.gitignore`. Download the manuals from the official links in
[manuals.json](manuals.json).
