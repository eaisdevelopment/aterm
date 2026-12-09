"""Reuse the core row actors in an installed source/Weston rollback fixture.

Only export metadata, private-display capture and compositor resizing differ.
Every existing check and its condition/deadline remains in the generated actor.
The root rollback controller owns containment, identities and exact cleanup.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import sys
import textwrap


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError('Historical actor changed; review its adaptation')
    return source.replace(old, new, 1)


def function(source: str, name: str, replacement: str) -> str:
    matches = [node for node in ast.parse(source).body
               if isinstance(node, ast.FunctionDef) and node.name == name]
    if len(matches) != 1:
        raise ValueError('Expected exactly one capture function')
    node, = matches
    lines = source.splitlines(keepends=True)
    lines[node.lineno - 1:node.end_lineno] = [textwrap.dedent(replacement).strip() + '\n']
    return ''.join(lines)


def checks(source: str) -> list[str]:
    """Preserve the full check calls, including predicates rather than just names."""
    return sorted(ast.dump(node, include_attributes=False)
                  for node in ast.walk(ast.parse(source))
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                  and node.func.id == 'check')


def prepare(source: Path, output: Path) -> dict:
    """Generate actors only after the root rollback fixture has validated inputs."""
    if output.exists():
        raise ValueError('New actor output required')
    output.mkdir(mode=0o755)
    sys.path.insert(0, str(source / 'tests/acceptance/core_replay'))
    from adapt import materialize
    generated = materialize(output / 'core')
    capture_import = ('from tests.acceptance.debian_gui_lifecycle import capture_display\n'
        'from tests.waiting import iterate_gtk, wait_until\n'
        'def installed_capture(output):\n'
        '    window.get_display().flush()\n'
        '    wait_until(lambda: False, timeout=0.3, iterate=iterate_gtk)\n'
        '    environment = os.environ.copy()\n'
        '    if environment["GDK_BACKEND"] == "wayland":\n'
        '        environment["DISPLAY"] = environment["AD_TEST_OUTER_DISPLAY"]\n'
        '    environment["GDK_BACKEND"] = "x11"\n'
        '    capture_display(output, environment)\n')
    installed_import = ('import aterm as installed_product\n'
        'assert Path(installed_product.__file__).resolve().parent.parent == '
        'Path(os.environ["ATERM_INSTALLED_SOURCE"])\n'
        'assert (Path(os.environ["ATERM_INSTALLED_SOURCE"]) / "_version.txt").read_text()'
        '.splitlines()[1] == os.environ["ATERM_INSTALLED_SHA"]\n')
    records = {}
    for name in ('continuity', 'terminal', 'files'):
        original = (source / 'tests/acceptance/workspace_continuity_live.py' if name == 'continuity'
                    else output / 'core/newer' / (name + '_probe.py'))
        content = original.read_text()
        original_checks = checks(content)
        original_hash = hashlib.sha256(content.encode()).hexdigest()
        if name == 'continuity':
            # One provenance expression changes from a Git checkout to its
            # actual installed export marker. The check itself stays present.
            old = 'subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()'
            new = '(Path(os.environ["ATERM_INSTALLED_SOURCE"]) / "_version.txt").read_text().splitlines()[1]'
            content = replace_once(content, old, new)
            original_checks = checks(content)
            content = function(content, 'capture', '''
                def capture(window, name):
                    if args.pointer_evidence:
                        installed_capture(args.pointer_evidence / f"{os.environ['GDK_BACKEND']}-{name}.png")
            ''')
            # The shared capture helper refers to the actual app window.
            capture = capture_import.replace('window.get_display()', 'app.window.get_display()')
        elif name == 'terminal':
            content = function(content, 'capture', '''
                def capture(label):
                    installed_capture(Path(__file__).with_name(f"{backend}-{label}.png"))
            ''')
            old = '''        import json
        outputs = json.loads(subprocess.check_output(["swaymsg", "-t", "get_outputs"], text=True, timeout=5))
        current_output, = [output for output in outputs if output["active"]]
        changed = json.loads(subprocess.check_output(
            ["swaymsg", "--", "output", current_output["name"], "mode", "--custom", "920x900"],
            text=True, timeout=5))'''
            new = '''        xdo("windowsize", xid, "920", "900")
        geometry = subprocess.check_output(["xdotool", "getwindowgeometry", "--shell", xid],
                                           env=env, text=True, timeout=5)
        changed = [{"success": "WIDTH=920" in geometry.splitlines()
                    and "HEIGHT=900" in geometry.splitlines()}]'''
            content = replace_once(content, old, new)
            capture = capture_import
        else:
            old = '''        if backend == "wayland":
            window.get_display().flush()
            until(lambda: False, 0.8)
            grim = Path("/usr/bin/grim")
            command = [str(grim), str(output)]
        else:
            until(lambda: False, 0.25)
            command = ["scrot", "-o", str(output)]
        subprocess.run(command, env=env, check=True, timeout=5)'''
            content = replace_once(content, old, '        installed_capture(output)')
            capture = capture_import
        if checks(content) != original_checks:
            raise ValueError('Historical checks or their predicates changed')
        # Insert after imports/provenance setup, before any app activation.
        content = replace_once(content, 'require_isolated_environment(__file__)\n',
            'require_isolated_environment(__file__)\n' + installed_import + capture)
        target = output / (name + '.py')
        target.write_text(content)
        target.chmod(0o644)
        compile(content, str(target), 'exec')
        records[name] = {'original_sha256': original_hash,
                         'adapted_sha256': hashlib.sha256(content.encode()).hexdigest(),
                         'checks_preserved': len(original_checks), 'path': str(target)}
    (output / 'adaptations.json').write_text(json.dumps({
        'generated_core_sources': generated, 'actors': records,
        'changes': ['export-marker provenance', 'private GDK display capture',
                    'actual Weston outer-output resize instead of Sway IPC'],
        'fixture_api': ['startup recovery response', 'dirty Save/Discard/Cancel choices',
                        'rename dialog text/response', 'menu item selection'],
        'native_input': ['mixed tab drags', 'tab/file/folder right clicks', 'menu Return'],
        'normal_entrypoint_mapping': False,
    }, indent=2) + '\n')
    return records
