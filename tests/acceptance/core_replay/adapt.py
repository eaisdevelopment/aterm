"""Adapt source-only retained probes; never import old logs or assembler output."""

from pathlib import Path
import re

from common import HERE, digest, load_json
from safety import SafetyError


def replace(source: str, current: str, updated: str) -> str:
    if current not in source:
        raise ValueError(f"Replay template changed: {current}")
    return source.replace(current, updated, 1)

def workspace(source: str) -> str:
    source = replace(source, "from aterm.files import COL_KIND, KIND_ERROR",
                     "from aterm.files import COL_KIND, KIND_ERROR\nfrom aterm.navigator import COL_ID")
    source = replace(source, "app.do_activate()\nwindow = app.window", '''# This retained component restart predates WM-07's required startup choice.
# Answer only that actual dialog through fixture API; never call this native
# D30 acceptance or intercept normal-launch, corrupt-config or other dialogs.
startup_choice = []
if phase == "restart":
    def restore_workspace_fixture():
        for dialog in Gtk.Window.list_toplevels():
            if (isinstance(dialog, Gtk.MessageDialog) and dialog.get_mapped()
                    and dialog.get_title() == "Recover last workspace?"
                    and dialog.props.text == "Recover last workspace?"):
                startup_choice.append("restore")
                dialog.response(Gtk.ResponseType.YES)
                return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE
    GLib.timeout_add(20, restore_workspace_fixture)
app.do_activate()
if phase == "restart":
    check("fixture.restore-latest.api", startup_choice == ["restore"],
          mechanism="Gtk.Dialog.response; component setup, not native recovery acceptance")
window = app.window''')
    original = '''    check("A2.move", app.layout_editor.move_project_to_group(first.id, group.id))
    check("A2.rename", app.rename_project(first.id, "Renamed project"))
    check("A2.reorder", app.layout_editor.move_project(first.id, -1))
    check("A2", app.state.groups[1].projects[0].id == first.id
          and app.state.groups[1].projects[0].name == "Renamed project"
          and project_by_id(first.id).path == str(folders[0])
          and identities == {name: snapshot(name) for name in identities})'''
    updated = '''    def navigator_projects():
        nav = app.navigator
        group_row = nav._find_group_iter(group.id)
        return [row[COL_ID] for row in nav.store[nav.store.get_path(group_row)].iterchildren()]

    check("A2.move", app.layout_editor.move_project_to_group(first.id, group.id))
    stored = [project.id for project in app.state.groups[1].projects]
    check("A2.before-rename-order", navigator_projects() == [first.id, third.id])
    check("A2.rename", app.rename_project(first.id, "Renamed project"))
    check("A2.reorder", navigator_projects() == [third.id, first.id],
          mechanism="alphabetical navigator order updates after rename")
    check("A2.saved-order-preserved", [project.id for project in app.state.groups[1].projects] == stored)
    check("A2", project_by_id(first.id).name == "Renamed project"
          and project_by_id(first.id).path == str(folders[0])
          and identities == {name: snapshot(name) for name in identities})'''
    return replace(source, original, updated)


def owner(source: str) -> str:
    return replace(source, '''    app.show_group_grid(group.id)
    check("C-04.grid", not terminal.get_sensitive())
    wrapper = app.add_terminal_wrapper
    x, y = wrapper.translate_coordinates(window, wrapper.get_allocated_width() // 2,
                                          wrapper.get_allocated_height() // 2)
    subprocess.run(["xdotool", "mousemove", "--window", pointer_window, str(x), str(y)],
                   env=display_env, check=True, timeout=4)
    tooltip = until''', '''    wrapper = app.add_terminal_wrapper
    before = [wrapper.get_allocated_width(), wrapper.get_allocated_height()]
    allocations = []
    handler = wrapper.connect("size-allocate", lambda _widget, allocation:
                              allocations.append([allocation.width, allocation.height]))
    try:
        app.show_group_grid(group.id)
        check("C-04.grid", not terminal.get_sensitive())
        check("C-04.grid-allocation", until(lambda: bool(allocations)),
              before=before, observed=allocations)
    finally:
        wrapper.disconnect(handler)
    x, y = wrapper.translate_coordinates(window, wrapper.get_allocated_width() // 2,
                                          wrapper.get_allocated_height() // 2)
    subprocess.run(["xdotool", "mousemove", "--window", pointer_window, str(x), str(y)],
                   env=display_env, check=True, timeout=4)
    def pointer_inside():
        px, py = wrapper.get_pointer()
        return 0 <= px < wrapper.get_allocated_width() and 0 <= py < wrapper.get_allocated_height()
    check("C-04.pointer-inside", until(pointer_inside), pointer=list(wrapper.get_pointer()),
          requested=[x, y], allocation=[wrapper.get_allocated_width(), wrapper.get_allocated_height()])
    tooltip = until''')


def lifecycle(source: str) -> str:
    """Keep persisted-config crash assertions while explicitly answering WM-07 setup."""
    source = replace(source, "from gi.repository import GLib", "from gi.repository import GLib, Gtk")
    return replace(source, "    app.do_activate()\n    window = app.window", '''    startup_choice = []
    if phase != "initial":
        def keep_saved_workspace_fixture():
            for dialog in Gtk.Window.list_toplevels():
                if (isinstance(dialog, Gtk.MessageDialog) and dialog.get_mapped()
                        and dialog.get_title() == "Recover last workspace?"
                        and dialog.props.text == "Recover last workspace?"):
                    # A SIGKILL can follow config persistence before its backup.
                    # Preserve that accepted config, including the created pane;
                    # do not roll it back to an older automatic snapshot.
                    response = (Gtk.ResponseType.APPLY
                                if dialog.get_widget_for_response(Gtk.ResponseType.APPLY) is not None
                                else Gtk.ResponseType.YES)
                    startup_choice.append(int(response))
                    dialog.response(response)
                    return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE
        GLib.timeout_add(20, keep_saved_workspace_fixture)
    app.do_activate()
    if phase != "initial":
        check("fixture.keep-saved-workspace.api", len(startup_choice) == 1,
              response=startup_choice,
              mechanism="Gtk.Dialog.response; component setup, not native recovery acceptance")
    window = app.window''')


def runner(source: str) -> str:
    """Retain native Sway/XTEST routing while replacing historical path assumptions."""
    source = source.replace('Path("/tmp/at-sec13-rows.HzOpsv/pkg/install/usr")',
                            'Path(os.environ["ATERM_REPLAY_SWAY_PREFIX"])')
    source = source.replace('--config-file=/tmp/at59-grid-reflow.0fjLr4/session.conf',
                            '--config-file=tests/acceptance/isolated-session.conf')
    source = source.replace('"/tmp/aterm-release-baseline.8Tn0p5/sway.conf"',
                            'str(Path(os.environ["ATERM_REPLAY_ROOT"]) / "sway.conf")')
    source = source.replace('("tmux", "config", "runtime")',
                            '("tmux", "config", "runtime", "cache", "data", "state", "home")')
    source = source.replace('("tmux", "config", "runtime", "cache", "data", "state")',
                            '("tmux", "config", "runtime", "cache", "data", "state", "home")')
    if 'prefix="aterm-ad-run-"' in source:
        source = source.replace('prefix="aterm-ad-run-"', 'prefix="r-"')
        source = replace(source, '    compositor = None', '''    env.update(HOME=str(root / "home"), XDG_CACHE_HOME=str(root / "cache"),
               XDG_DATA_HOME=str(root / "data"), XDG_STATE_HOME=str(root / "state"),
               ATERM_TELEMETRY_RUNTIME=str(root / "runtime"), ATERM_NO_SCOPE="1",
               MESA_SHADER_CACHE_DISABLE="true")
    for name in ("DBUS_SESSION_BUS_ADDRESS", "AT_SPI_BUS_ADDRESS", "SESSION_MANAGER", "WAYLAND_SOCKET"):
        env.pop(name, None)
    compositor = None''')
    source = source.replace('"runtime"', '"r"').replace('"runtime/', '"r/')
    source = re.sub(r'\[\*prefix,\s*"/usr/bin/python3",\s*\*cmd\]',
                    '[*prefix, "/usr/bin/python3", os.environ["ATERM_REPLAY_OBSERVER"], "--", *cmd]', source)
    for server in ("aterm", "default"):
        source = source.replace(f'["/usr/bin/tmux", "-L", "{server}", "kill-server"]',
            '["/usr/bin/tmux", "-S", str(root / "tmux" / f"tmux-{os.getuid()}" / "' + server + '"), "kill-server"]')
    return source


def contract(source: str) -> str:
    source = runner(source)
    source = source.replace('prefix="aterm-contract-"', 'prefix="r-"')
    source = replace(source, '        source = root / "source"\n        with tarfile.open(fileobj=io.BytesIO(archive)) as packed:\n            packed.extractall(source, filter="data")',
                     '        source = REPO  # Import the exact frozen supplied checkout, never an old export.')
    source = source.replace('"source", "config", "data", "cache", "state", "r", "tmux"',
                            '"source", "config", "data", "cache", "state", "r", "tmux", "home"')
    source = replace(source, '        compositor = None',
                     '        env.update(HOME=str(root / "home"), ATERM_TELEMETRY_RUNTIME=str(root / "r"), ATERM_NO_SCOPE="1")\n        compositor = None')
    source = source.replace('"/usr/bin/python3", *command',
                            '"/usr/bin/python3", os.environ["ATERM_REPLAY_OBSERVER"], "--", *command')
    return source


def newer_driver(source: str) -> str:
    # This one probe launches its own private bus *inside* run_contained.
    # Its parent must reach the disposable user manager, rather than the GUI
    # bus used by every other probe. Keep the Wayland socket absolute when
    # restoring the manager's runtime directory.
    source = replace(source, '''        def run(cmd, log_name, timeout=70):
            with (evidence / log_name).open("w") as log:''', '''        def run(cmd, log_name, timeout=70):
            launch_prefix, child_env = prefix, env
            if job == "containment":
                child_env = env | {"XDG_RUNTIME_DIR": "/run/user/12345",
                                   "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/12345/bus"}
                if backend == "wayland":
                    child_env["WAYLAND_DISPLAY"] = str(Path(env["XDG_RUNTIME_DIR"]) / env["WAYLAND_DISPLAY"])
                launch_prefix = (["xvfb-run", "-a", "-s", "-screen 0 1600x1000x24"]
                                 if backend == "x11" else [])
            with (evidence / log_name).open("w") as log:''')
    source = replace(source, '[*prefix, "/usr/bin/python3", os.environ["ATERM_REPLAY_OBSERVER"], "--", *cmd],\n                    env=env,',
                     '[*launch_prefix, "/usr/bin/python3", os.environ["ATERM_REPLAY_OBSERVER"], "--", *cmd],\n                    env=child_env,')
    body = '''    if job == "normal-launch":
            run([str(Path(os.environ["ATERM_REPLAY_OBSERVER"]).with_name("normal_launcher.py"))], f"{backend}-normal-launch.log", 100)
        elif job == "continuity":
            for phase in ("initial", "restart"):
                run(["tests/acceptance/workspace_continuity_live.py", phase, str(root),
                     "--pointer-evidence", str(evidence),
                     *(["--saved-workspace-fixture"] if phase == "restart" else [])],
                    f"{backend}-continuity-{phase}.log", 120)
        elif job == "terminal-menu":
            run([str(evidence / "terminal_probe.py"), str(root)], f"{backend}-terminal-menu.log", 120)
        elif job == "files-menu":
            run([str(evidence / "files_probe.py"), str(root)], f"{backend}-files-menu.log", 120)
        elif job == "overview":
            run(["tests/acceptance/all_terminals_live.py", "--screenshot", str(evidence / f"{backend}-overview.png")], f"{backend}-overview.log", 160)
        elif job == "history-find":
            run(["tests/acceptance/history_find_live.py", "--screenshot", str(evidence / f"{backend}-history-find.png")], f"{backend}-history-find.log", 160)
        elif job == "config-recovery":
            run(["tests/acceptance/config_recovery_live.py"], f"{backend}-config-recovery.log", 160)
        elif job == "navigator":
            run(["tests/acceptance/navigator_search_live.py", "--keys", keyboard,
                 "--screenshot", str(evidence / f"{backend}-navigator.png")], f"{backend}-navigator.log", 100)
        elif job == "viewer-navigation":
            run(["tests/acceptance/viewer_navigation_live.py", "--keys", keyboard,
                 "--with-wrap", "--evidence", str(evidence)], f"{backend}-viewer-navigation.log", 160)
        elif job == "containment":
            run(["tests/acceptance/containment_live.py"], f"{backend}-containment.log", 120)
        elif job == "keys":'''
    return replace(source, '    if job == "keys":', body)


def materialize(output: Path) -> dict[str, str]:
    """Copy only pinned source inputs, then hash the executable adaptations."""
    provenance = load_json(HERE / "source-provenance.json")
    generated = {}
    for entry in provenance["inputs"]:
        relative = Path(entry["file"])
        if relative.is_absolute() or ".." in relative.parts or relative.suffix != ".src":
            raise SafetyError("unsupported source input path")
        original = HERE / relative
        if digest(original) != entry["sha256"]:
            raise SafetyError("retained source input hash differs")
        target_relative = relative.relative_to("inputs").with_suffix("")
        target = output / target_relative
        content = original.read_text()
        if str(target_relative) == "inherited/workspace/workspace.py":
            content = workspace(content)
        if str(target_relative) == "inherited/owner/owner.py":
            content = owner(content)
        if str(target_relative) in ("inherited/lifecycle/lifecycle.py",
                                    "inherited/lifecycle-live-verified/lifecycle.py"):
            content = lifecycle((HERE / "inputs/inherited/lifecycle-live-verified/lifecycle.py.src").read_text())
        if str(target_relative) == "exact-features/created_recovery.py":
            content = replace(content, 'assert __version__ == "1.0.0"',
                              'assert __version__ == os.environ["ATERM_REPLAY_VERSION"]')
        if str(target_relative) in ("exact-features/created_recovery.py",
                                    "exact-features/ownership_instrumented.py",
                                    "exact-features/marked_instrumented.py"):
            condition = 'args.phase == "restart"' if target.name == "marked_instrumented.py" else 'phase == "restart"'
            indent = "    " if target.name == "marked_instrumented.py" else ""
            content = replace(content, indent + 'app.do_activate()',
                indent + f'if {condition}:\n'
                + indent + '    from tests.acceptance.workspace_startup_fixture import activate_saved_workspace_fixture\n'
                + indent + '    activate_saved_workspace_fixture(app)\n'
                + indent + 'else:\n' + indent + '    app.do_activate()')
        if target.name in ("run.py", "direct-run.py"):
            content = contract(content) if str(target_relative) == "switcher-contract/run.py" else runner(content)
        if str(target_relative) == "inherited/features/run.py":
            content = replace(content,
                'run([script, phase, str(root), "--keys", keyboard, *options], f"{backend}-{phase}.log")',
                'run([script, phase, str(root), "--keys", keyboard, *options,\n'
                '                     *(["--restore-workspace-fixture"] if phase == "restart" else [])],\n'
                '                    f"{backend}-{phase}.log")')
        if str(target_relative) == "inherited/features/diagnostic.py":
            content = replace(content,
                '''                def wheel(button: str, repeat: str = "1") -> None:
                    pointer(*move(window.get_allocated_width() * 2 // 3,
                                  window.get_allocated_height() // 2),
                            "click", "--repeat", repeat, "--delay", "1", button)''',
                '''                def wheel(button: str, repeat: str = "1", *, target=None) -> None:
                    target = tab._vte if target is None else target
                    check("fixture.wheel-target-mapped", target.get_mapped())
                    width, height = target.get_allocated_width(), target.get_allocated_height()
                    x, y = target.translate_coordinates(window, width // 2, height // 2)
                    pointer(*move(x, y))
                    def inside():
                        px, py = target.get_pointer()
                        return 0 <= px < width and 0 <= py < height
                    check("fixture.wheel-pointer-inside", until(inside),
                          pointer=list(target.get_pointer()), size=[width, height],
                          requested=[x, y])
                    pointer("click", "--repeat", repeat, "--delay", "1", button)''')
            content = replace(content, '                    wheel("5")\n',
                              '                    wheel("5", target=program_tab._vte)\n')
            content = replace(content,
                'position=pane_value("#{scroll_position}"), events=scroll_events)',
                'position=pane_value("#{scroll_position}"), events=scroll_events,\n'
                '                      pointer=list(tab._vte.get_pointer()),\n'
                '                      vte_size=[tab._vte.get_allocated_width(), tab._vte.get_allocated_height()],\n'
                '                      vte_origin=list(tab._vte.translate_coordinates(window, 0, 0)),\n'
                '                      requested_pointer=[window.get_allocated_width() * 2 // 3,\n'
                '                                         window.get_allocated_height() // 2])')
        content = content.replace('Path(__file__).parent / "wayland-frames-tools/usr/bin/grim"', 'Path("/usr/bin/grim")')
        compile(content, str(target), "exec")
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_text(content)
        generated[str(target_relative)] = digest(target)
    newer = output / "newer/run.py"
    newer.write_text(newer_driver((output / "inherited/workspace/run.py").read_text()))
    compile(newer.read_text(), str(newer), "exec")
    generated["newer/run.py"] = digest(newer)
    (output / "sway.conf").write_text("xwayland disable\ndefault_border none\n")
    generated["sway.conf"] = digest(output / "sway.conf")
    return generated
