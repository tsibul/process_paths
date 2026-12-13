# MeasureTwice: development rules

Rules of the customer. The product is a free desktop tool (PySide6/Qt) of the same customer
as VATelse.

## How we work

1. Thoughts and questions first; code only on a direct command. "Do not edit" is kept literally.
2. Short, without wordiness. One action, then a check.
3. Questions to the customer are numbered; the answer "yes" accepts the proposed variant. A
   question of a child session goes with its prefix (`mt-styles-1`). The same question is not
   asked twice.
4. Nothing beyond what is asked: no fields, functions, screens. A proposal to add something is
   explicit, with a reason; the customer decides.
5. Do not state what is not checked. The unknown is an open question.
6. Technical decisions that do not change the agreed behaviour (fixing errors, internals of the
   code, tests, formatting) are made without a question; one line about them goes in the report.
   A change of behaviour is the customer's decision.
7. External models (`ext-llm`) are used instead of Claude for open material: site texts, guides, translations, code of open repositories. Closed material (code of closed projects, specifications, client data, secrets, the server, releases) goes to Claude only. The order by tier; the next one is taken when the previous refuses or hits a limit (429, 503). Reading and search: gemini-flash-lite-latest → qwen3.8-27b → Haiku. Routine and translation: gemini-flash-latest → gemini-flash-lite-latest → glm-5.3 (spare: deepseek-v4.1-flash) → Sonnet. Complex: gemini-4-hydrogen → gemini-flash-lite-latest → kimi-k3.1-pro → Opus. The senior Gemini models hit the limit fast, so gemini-flash-lite-latest usually works. Fable is Claude only. Gemini: free models only (`ext-llm -p gemini`). Ask the user before a move to Claude; without an answer, wait. Claude checks the result of an external model. The order is a trial one and changes with experience.

## Code

- Python 3.14, PySide6, `uv`. Linux first, the code stays portable: paths through `pathlib`,
  text read and written with `encoding="utf-8"`.
- Everything is in English: code, comments, commit messages. Interface texts are written in
  English (the source language) and translated into the interface languages by the `.ts` files.
- Docstrings in English, reST format (`:param`, `:return`, `:rtype`).
- Code is written to be read by a person, not compressed: one statement per line, indent of
  4 spaces.
- `ruff` (`uvx ruff@0.17.6`) is clean for the whole repository: `check` and `format --check`.
  Errors are fixed, not silenced by blanket ignores.
- No duplicate code: look for a ready function before writing a new one; a repeated piece goes
  to a common function. Before a merge, `jscpd` (`npx jscpd@5.4.3`, config `.jscpd.json`) runs and the agent
  reads its report.
- Tests with `pytest` (`QT_QPA_PLATFORM=offscreen`).

## Interface style

- The look is decided in one place, `measure_twice/ui/style.py`: colours, the font, sizes.
  The rest of the code uses its tokens only; no colour literal and no font name elsewhere.
- Colours are the tokens of `LIGHT` and `DARK` in `style.py` (the dark theme, the Theme switch
  under More and the `system` mode are approved): the accent is indigo, `OK` is green, `WARN`
  is amber, `ERR` is red, the line colours of the variants are `SERIES`. A change of a colour is
  a change of a value there, not a new literal elsewhere. The report on paper uses the light set.
- The font is Inter (three static files 400/600/700 in `measure_twice/data/`, licence `OFL.txt`), set explicitly in
  one parameter; the font of the system or of Qt is not used for text. Numbers stay in the
  system monospace font (`mono()`), by the decision of 28 Nov.
- New screens take their styles from the approved ones; new styles for each screen are not
  written.

## Branches and release

- Two permanent branches: `main` holds only what is ready to release, `develop` is the build of
  the work. `main` stands in the main folder of the repository, `develop` in its own permanent
  folder beside it (`process_paths-develop`); nobody switches these folders.
- Sessions work in `.claude/worktrees/…`, branches are cut from `develop`. A child session runs
  the tests of its part only; the full run is on `develop` before the merge into `main`.
- The full test run of `develop` is `packaging/full_test.sh`: it records the tested commit.
- A release is one command of the customer from the main folder: `packaging/ship.sh <version>`;
  it merges `develop` into `main` by fast-forward, pushes, tags and publishes. An urgent fix: a
  branch from `main`, merged into `main` and at once into `develop`.
- A script that publishes (`packaging/sign_latest.py`, `make_latest.py`, `publish_apt.sh`, `release.sh`; every new one too) first runs
  `packaging/release_guard.py`: the main folder (not a worktree), branch `main`, HEAD equal to
  `origin/main`, nothing uncommitted; otherwise it stops with `STOP: <reason>`. The check is in
  that one file; a new publishing script calls it and does not repeat it.

## Git

- Commit message: `<type>(<block>): <what is done>`, in English, up to 72 characters, no final
  dot. Example: `feat(ui): Inter font set in one place`.
- Types: `feat`, `fix`, `refactor` (no change of behaviour), `test`, `docs`, `build`
  (packaging, dependencies), `chore` (environment).
- The block is a functional part, not a file name; those in the history are `ui`, `core`,
  `calc`, `edit`, `store`, `report`, `export`, `i18n`, `ai`, `packaging`, `docs`, `env`. If
  several are touched, the main one is written.
- The body is only the "why", when it is not seen from the code; no lists of files.
- No `Co-Authored-By` lines and no other marks of AI authorship.
- Small, meaningful commits.
