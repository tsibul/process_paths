# Measure Twice — what it is and how it works

## 1. What the program is for

The program compares several variants of doing the same job: how much labour each one takes and how safe it is — which checks are skipped in it.

Main example. A manufacturing company with about 3000 items with specifications. It needs a warehouse in its accounting system: stock balances, movements and specifications. The question: set up the warehouse in a separate database of the accounting system, or write an import from the CSV reports of the old system?

- Variant A: a warehouse in a separate database, a new accounting scheme, specifications transferred by hand, half a year of parallel accounting.
- Variant B: the old system stays; an import loads its CSV reports every day.

The program does not choose for the person. For each variant it shows two things — labour and the risk left from skipped checks. The person decides.

What the program does not do:

- it does not invent variants or judge them itself: the numbers come only from what the user entered;
- it does not use the network except to check for a new version, and the model data never leaves the computer; it has no accounts, server or shared work; exchange is by files;
- it does not draw process diagrams (there are two charts);
- it does not handle forks: a variant is a chain of steps without branches; a fork is written as two variants;
- time and money are not part of the calculation. Waiting is shown separately.

---

## 2. The model behind it

A process is broken down into elementary parts. Each part below is defined once and builds on the previous ones.

### What a process is described by

**Entity** — something that has a state and that the steps of the process change.

**Axis** — one independent attribute of an entity. An entity can have several axes. If two attributes change independently, they are two axes, not one axis with a list of combinations.

**Value** — one of the states of an axis. An axis has a list of values; the first value is the initial one.

**Slice** — the values of all axes of all entities at one moment. The initial slice is everything on the first values. The final slice is after the last step.

**Kind** (of transition) — a change of the value of one axis of one entity: it was "from", it becomes "to". Nothing else changes in a transition. A kind may have a condition: it is possible only if other axes already have the named values. A kind describes a change of state, not the action of a particular person.

**Transition** — a kind applied in a variant. It is set by four names: kind, executor, instrument, scope.

- **Executor** — who does it: a person, a program, a device.
- **Instrument** — what it is done with. It only describes; it is not part of the calculation.
- **Scope** — what the action applies to: each unit, or once for the whole batch.

**Variant** — a linear chain of transitions starting from the initial slice. There are no forks: a fork is written as two variants. A variant is run step by step: for each transition the current value of the axis must equal "from", and the condition must be met. The first step where this is not so is an error. Variants with the same task are compared with each other. A variant can be "Ours" or "Theirs" — this shows whose way it is.

**Step** (a person's step) — a step of a variant as a person would say it. It can expand into several transitions. A step without a transition is allowed; the window shows it in grey ("No transitions").

### How labour is counted

**Normalization** — the numbers of the project. There are four kinds:

- **cost of a kind** — how much labour such a change of state costs;
- **executor coefficient** — how many times more or less costly this executor's labour is than the base; 0 — the labour is not counted (for example, a program);
- **scope coefficient** — the share that falls on one unit: for "each" — 1, for "once per batch" — 1 / batch size;
- **check price** — see the next section.

**Weight of a transition** = cost of the kind × scope coefficient × executor coefficient. **Weight of a variant** is the sum of the weights of its transitions. This is the Labour of the variant: for each executor separately and in total. The app only multiplies and adds the numbers.

**Cost unit** — one for the whole project, chosen by the user. The app does not know the unit.

**Zero weight** — a flag of a kind: the transition stays in the variant, its labour is 0.

**Waiting** — a kind of transition that lasts hours or days (a day is 24 hours). It has no labour cost. Waiting is summed separately from labour. You can set how much labour an hour of waiting costs; then "Labour + waiting" is also calculated.

### How safety is assessed

**Check** — a flag of a kind: it confirms that the result is correct and changes nothing in the subject of the work. **Check axis** — the axis that such a kind changes; usually two values: "not checked" and "checked".

**Skipped check** — a check axis that stayed on its initial value: the check was not done. **Check price** — a number the person assigns.

**Risk left** — the sum of the check prices of the skipped checks of a variant, in the same unit as labour. It is counted at the final slice and at every named **Slice**: a moment set by a condition on states or by a place in the variant.

**Errors without an axis** — errors that have no state or no axis of their own. They are shown as a separate list and are not counted.

From this the program calculates two things: the labour of a variant and its risk left (section 3).

---

## 3. How it works

The user's steps follow the order that comes from the model. Terms are as in section 2.

### Three ways to enter a project

- **With a chat AI.** The app provides ready prompts. The user pastes them into any AI chat, works through the process with it and pastes the answer back ("✦ Add with AI"). The app itself uses no AI and names no model. The person assigns the numbers; the AI suggests them and asks, and does not invent them silently.
- **From a file.** A ready project file (JSON) is loaded into the app.
- **From scratch, by hand.** An empty project ("+ New ▾ → Empty") is filled in in the window.

In every case the steps are the same.

### The user's steps

1. **Break the process down.** Name the entities, their axes and values; the first value of each axis is the initial one.
2. **Define the transitions.** For each change of value, write a kind, with a condition if needed. For each transition in a variant, name the executor, the instrument and the scope. Write a step that lasts hours or days as waiting.
3. **Set the normalization.** Choose the cost unit. Set the cost of each kind, and the coefficient of each executor and each scope. If needed, set how much labour an hour of waiting costs; zero weight — for a transition that stays in the variant without labour.
4. **Add checks and check prices.** Mark the kinds that are checks; for each check axis assign a check price. If you wish, set named slices — the moments at which skipped checks are counted.
5. **Build the variants.** Write the chains of transitions; for each variant give a task, so that it is compared with the other variants of the same task; mark whether it is mine or another's. If you wish, write the steps that the transitions are broken down into.
6. **Load and check.** The app checks the data: all names exist, each transition starts from the current value of the axis, the conditions are met. If there are errors, the app shows the full list of remarks with their place. When working with an AI, the list is copied back into the chat and the corrected answer is pasted.

### Order from the first launch

1. On first launch the app opens an example (warehouse or import). If the example is removed, it can be brought back with "+ New ▾ → Example".
2. The user creates their own project in one of the three ways and goes through the steps above.
3. The app shows a comparison table: it can be sorted, filtered to mine and another's, and a variant can be expanded by steps.
4. Names, variants and numbers can be edited in the window; the comparison is recalculated at once. A variant can be copied and the copy changed.
5. Under the table there are two charts: "Labour by step" — labour accumulated step by step, "Checks done by step" — the sum of the prices of the checks done, step by step. The "Step chains" tab shows each variant as a chain of a person's steps with their transitions.
6. The table can be exported to Markdown and CSV. Projects are stored in one file on the user's computer.

### What comes out

For each variant:

1. **Labour** — the weight of the variant, by executor and in total; separately — waiting and, if the price of an hour is set, "Labour + waiting".
2. **Safety of the scheme** — which checks are skipped and the risk left at the final slice and at every named slice.
3. As a separate list — errors without an axis; they are not counted.

The calculation uses exact fractions; the screen shows two decimal places.
