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
  to a common function. Before a merge, `jscpd` runs and the agent reads its report.
- Tests with `pytest` (`QT_QPA_PLATFORM=offscreen`).

## Interface style

- The look is decided in one place, `measure_twice/ui/style.py`: colours, the font, sizes.
  The rest of the code uses its tokens only; no colour literal and no font name elsewhere.
- Palette: Primary, Secondary, Neutral, consistent with each other. In each, shade `:500` is the
  main one and `:100` is the hover; the text, the borders and the like are Primary:900, the muted
  text is Neutral:500, the dimming under a dialog is Neutral:900, the text of warnings and errors
  is Secondary:900. There are no other colours; warnings and errors use Secondary. The window
  background is white.
- The font is Inter (the file in `measure_twice/data/`, licence `OFL.txt`), set explicitly in
  one parameter; the font of the system or of Qt is not used for text. Numbers stay in the
  system monospace font (`mono()`), by the decision of 28 Nov.
- New screens take their styles from the approved ones; new styles for each screen are not
  written.

## Git

- Commit message: `<type>(<block>): <what is done>`, in English, up to 72 characters, no final
  dot. Example: `feat(ui): Inter font set in one place`.
- Types: `feat`, `fix`, `refactor` (no change of behaviour), `test`, `docs`, `chore`
  (environment, dependencies), `style` (formatting only).
- The block is a functional part, not a file name: `ui`, `calc`, `project`, `export`, `report`,
  `i18n`, `ai`, `env`, `docs`. If several are touched, the main one is written.
- The body is only the "why", when it is not seen from the code; no lists of files.
- No `Co-Authored-By` lines and no other marks of AI authorship.
- Small, meaningful commits.
