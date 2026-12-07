# First internal demo

**Audience:** colleagues seeing the project for the first time. **Duration:**
8–10 minutes, followed by questions. **Aim:** show useful working software and
its boundaries, then collect concrete workflow feedback.

Start with the [one-page brief](brief.md). The current release is ATerm 1.3.2.
You can demonstrate the normal installed
application and your usual workspace. The sample-project launcher is optional;
it is not part of the application update. Record the actual version from
**About ATerm**.

## Prepare before colleagues arrive

For the normal app, install the current update, restart when convenient and
choose suitable projects without private material on screen. Skip the optional
fixture setup below if you will use that workspace. The walkthrough works with
your own project names in place of Atlas and Beacon.

### Optional sample workspace

1. Use Ubuntu 24.04 with the required GTK/VTE/tmux system packages. Choose a
   readable desktop scale and enlarge the window before the presentation.
2. From the checkout containing this kit, run:

   ```sh
   /usr/bin/python3 examples/prepare-demo.py
   ```

3. Copy the printed **Start or resume** command. Run it to open the separate
   demo window. It already contains **Demo → Atlas, Beacon**. The
   [example instructions](../../examples/README.md) explain its private paths.
4. Open **Help → About ATerm**. Check the version/revision, clean logo contour,
   complete wordmark and licence. Close the dialog.
5. Rehearse once on the same display backend you will present. Confirm project
   names fit, the Files panel is visible and the shortcuts reach the intended
   widget. Keep optional activity automation off. Use only the synthetic files.
6. Keep the printed launcher available for the restart demonstration. Do not
   use your normal desktop entry: it opens your normal profile, not the fixture.

No agent account, sign-in, telemetry installation or internet connection is
needed for this demo. The fixture disables automatic update checks so the
presentation stays reproducible and does not offer an unexpected download.

## Walkthrough

| Time | Show | Say | Visible evidence |
| --- | --- | --- | --- |
| 0:00–0:45 | Demo group and two projects | “ATerm keeps terminal work and files organised by project.” | Atlas and Beacon are distinct folders with separate workspaces. |
| 0:45–2:00 | Select Atlas; click **+ in Atlas**; run `python3 heartbeat.py` | “This is an ordinary foreground process, not a simulated terminal.” | A PID and elapsed time appear every two seconds. |
| 2:00–3:00 | Select Beacon; open a terminal there; run `pwd`; switch back | “The project controls where a new terminal starts.” | The button names the selected project; Beacon's path differs; Atlas's PID continues. |
| 3:00–4:00 | Group grid, then **Back to tabs**; **Go to Terminal…** | “Several live terminals can be viewed together or found by name.” | Existing output continues while the view changes. |
| 4:00–5:30 | Files → Atlas README; edit a demo task; Ctrl+F `workspace`; Ctrl+S | “Files are beside the work, with explicit saving.” | Find selects the text; the unsaved marker clears after saving. |
| 5:30–6:30 | **Save Layout As…**; load that saved layout | “A layout remembers the visible workspace; it is not a process checkpoint.” | The same terminal association and live worker remain. |
| 6:30–8:00 | Note PID; **Quit (sessions keep running)**; run the same private launcher again | “The GUI attaches to tmux; closing the GUI does not end the process.” | The PID is unchanged and elapsed time advanced while the window was closed. |
| 8:00–9:00 | About, manual update menu, known limits | “Here is what we can support and what is deliberately outside this release.” | Actual revision, update control and the scope list in the brief. Do not install an update during the demo. |
| 9:00–10:00 | Ask for feedback | “Which repeated task would this save you, and which interaction was unclear?” | Capture specific examples and confusion, not a general satisfaction score. |

Use a short terminal name such as **Atlas worker** if the tab label is long.
When demonstrating file conflicts or closing unsaved edits, use only fixture
files and explain **Cancel** before **Discard**. Those are optional extensions,
not prerequisites for the main story.

## Closing and recovery

End the heartbeat with Ctrl+C when no text is selected. In the private demo
window, use **Quit and Close All Sessions…**, review the named demo sessions,
and confirm only when the scope is correct. The setup deliberately does not
clean up automatically. Keep the directory for another take or remove it
manually after the sessions are finished.

If something goes wrong, describe the state on screen. Do not replace a failed
step with a claim that it passed. Use the [presenter notes](presenter-notes.md)
and [support guide](../troubleshooting.md). Never use `kill-server` or your live
profile as a presentation repair shortcut.

## Record after the session

Use the [feedback template](feedback-template.md). Record the date, actual version/revision, X11 or Wayland, display scale,
workflows demonstrated, failures, colleague questions and next actions. Native
injection used in automated release QA is distinct from the real interaction
observed in this internal demo. Keep any screenshots free of private projects,
terminal output or credentials.

## About appearance

These captures show the 1.3.2 application About flow on an isolated X11
display. They illustrate the cleaned artwork and compact dialog.
The HiDPI 2× check is recorded separately in the QA evidence.

| Light theme | Dark theme |
| --- | --- |
| ![About on a light theme](images/about-light.png) | ![About on a dark theme](images/about-dark.png) |
