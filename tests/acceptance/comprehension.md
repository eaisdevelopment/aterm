# Comprehension rows (QLT-50)

Four questions an operator must be able to answer **from the screen**, without reading the source
or this file. They are release-blocking from 0.2.1 (decision D-08). acodex runs them; the owner
signs each row.

Method: give the person the running application and the question, with no coaching. Write down
their answer verbatim before correcting anything. A row passes when the answer is right **and**
can be pointed at on screen.

---

## C-01 — Where will my keystrokes go?

**Ask:** "You clicked project B in the left panel, and its terminal took the keyboard. Now you
press the Down arrow once, so the list highlights project C. If you type a letter now, where does
it go?"

**Right answer:** nowhere near C — it stays in the project list. A click on a project hands the
keyboard to that project's terminal, and the selected project is no exception: clicking the row
that is already selected gives its terminal the keyboard; moving the cursor with the arrow keys
does not, because the cursor is not a choice. Pressing Enter on C, or opening a file, hands the
keyboard over as well. (A click on a group row changes nothing.)

**Point at:** type one letter — with C merely highlighted it does not reach C's terminal; then
click C and type again, and it does.

**Pass when:** the person says the arrow key leaves the keyboard in the tree *and* can show that a
click moves it, in both directions.

## C-02 — What does "Detached" mean for this terminal?

**Ask (with a terminal showing a Detached tab):** "The tab says Detached. Is the tmux session
behind it still there?"

**Right answer:** yes. Detached means this window has no attachment to the tmux session at the
moment; the session and whatever it is running are still alive, and Reattach puts the window back
onto it. It is not Ended, which means the session is gone and was not recovered.

**Point at:** the tab's status line and the Reattach button.

**Pass when:** the person says the session still exists, and distinguishes it from Ended without
being told the distinction.

## C-03 — Which sessions will "Quit and Close All Sessions" end?

**Ask (with two projects open, one of them outside the loaded layout):** "If you choose Quit and
Close All Sessions now, does the session in the project outside the loaded layout stop?"

**Right answer:** no. The dialog closes the sessions listed in the current layout and says so; a
live session that a layout change left outside it is not in that list and keeps running.

**Point at:** the scope sentence in the dialog, and the rows naming each project and terminal.

**Pass when:** the person reads the dialog and answers correctly *before* confirming, not after.

## C-04 — Which project will "+" open a terminal into?

**Ask (in a project view, then in a group grid):** "What project does the + button belong to
right now?"

**Right answer:** in project view the button's own label says which one — `+ in Billing API`; in a
group grid it is disabled, and the reason is in its tooltip, not the label, so the answer there is
"no project until I pick one".

**Point at:** first the label; then open the grid and hover the disabled button so its tooltip —
"Choose a project to open a terminal in it" — is on screen.

**Pass when:** the person names the project from the label in project view, *and* finds the grid
answer from the tooltip rather than guessing from the label alone.


---

## Sign-off

| Row | Tester | Date | Owner | Date |
|---|---|---|---|---|
| C-01 |  |  |  |  |
| C-02 |  |  |  |  |
| C-03 |  |  |  |  |
| C-04 |  |  |  |  |

A row that fails is fixed and re-run; it is never marked pass on a later build without a new run.
