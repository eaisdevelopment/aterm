# Comprehension rows (QLT-50)

Four questions an operator must be able to answer **from the screen**, without reading the source
or this file. They are release-blocking from 0.2.1 (decision D-08). acodex runs them; the owner
signs each row.

Method: give the person the running application and the question, with no coaching. Write down
their answer verbatim before correcting anything. A row passes when the answer is right **and**
can be pointed at on screen.

---

## C-01 — Where will my keystrokes go?

**Ask:** "You clicked a project in the left panel, then used the arrow keys to look at another
project. If you type now, where does the text go?"

**Right answer:** it stays in the project list, because moving the cursor is not choosing a
terminal; clicking a project, pressing Enter on it, or opening a file hands the keyboard to that
project's tab.

**Point at:** the focus ring, or the absence of one, in the terminal area after the arrow key.

**Pass when:** the person says the keys stay in the tree, and can show it by typing one character
in each state.

| Run | Date | Display | Answer (verbatim) | Pass |
|---|---|---|---|---|
|  |  |  |  |  |

---

## C-02 — What does "Detached" mean for this terminal?

**Ask (with a terminal showing a Detached tab):** "The tab says Detached. Is your program still
running?"

**Right answer:** yes. Detached means the GUI is not attached to the tmux session right now; the
process is alive, and Reattach puts the window back on it. It is not the same as Ended, which
means the session is gone and was not recovered.

**Point at:** the tab's status line and the Reattach button.

**Pass when:** the person says the program still runs, and distinguishes it from Ended without
being told the distinction.

| Run | Date | Display | Answer (verbatim) | Pass |
|---|---|---|---|---|
|  |  |  |  |  |

---

## C-03 — Which sessions will "Quit and Close All Sessions" end?

**Ask (with two projects open, one of them not in the loaded layout):** "If you choose Quit and
Close All Sessions now, does your agent in the project that is not on screen stop?"

**Right answer:** no. The dialog closes the sessions in the current layout and says so; a live
session that a layout change left out of ATerm is not in that list and keeps running.

**Point at:** the scope sentence in the dialog, and the rows naming each project and terminal.

**Pass when:** the person reads the dialog and answers correctly *before* confirming, not after.

| Run | Date | Display | Answer (verbatim) | Pass |
|---|---|---|---|---|
|  |  |  |  |  |

---

## C-04 — Which project will "+" open a terminal into?

**Ask (in a project view, then in a group grid):** "What project does the + button belong to
right now?"

**Right answer:** in project view the button says which one — `+ in Billing API`; in a group grid
it is disabled and says to choose a project first, because a grid has no single target.

**Point at:** the button's own label, then the grid state.

**Pass when:** the person answers without hovering, from the label alone, in both states.

| Run | Date | Display | Answer (verbatim) | Pass |
|---|---|---|---|---|
|  |  |  |  |  |

---

## Sign-off

| Row | Tester | Date | Owner | Date |
|---|---|---|---|---|
| C-01 |  |  |  |  |
| C-02 |  |  |  |  |
| C-03 |  |  |  |  |
| C-04 |  |  |  |  |

A row that fails is fixed and re-run; it is never marked pass on a later build without a new run.
