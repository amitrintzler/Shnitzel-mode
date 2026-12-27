"""The pilot runner, checked without any model call: a fake `claude` stands in for the real one."""
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('shnitzel_benchmark', ROOT / 'evals/benchmark.py')
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

FAKE = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
Path(os.environ["FAKE_LOG"]).open("a").write(json.dumps({"args": args, "home": os.environ.get("HOME"),
    "config": os.environ.get("CLAUDE_CONFIG_DIR"), "state": os.environ.get("SHNITZEL_STATE"),
    "logins": sorted(k for k in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY") if k in os.environ)}) + "\\n")
if args == ["--version"]:
    print("9.9.9 (Claude Code)"); sys.exit(0)
prompt = args[args.index("-p") + 1]
if "Savee" in prompt:
    app = Path("app.js"); app.write_text(app.read_text().replace("'Savee'", "'Save'")); answer = "Done."
else:
    answer = "It prints error: inventory file not found: inventory.json to stderr and exits with code 2."
# Open a skill named for the task, in this run's own transcript, as Claude Code would record it.
skill = "skill-b" if "Savee" in prompt else "skill-a"
transcript = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects/ws" / "s1.jsonl"
transcript.parent.mkdir(parents=True, exist_ok=True)
with transcript.open("a") as handle:
    handle.write(json.dumps({"message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": skill}}]}}) + "\\n")
tokens = int(os.environ.get("FAKE_TOKENS", "1000"))
print(json.dumps({"result": answer, "num_turns": 2, "session_id": "s1", "total_cost_usd": 0.01, "is_error": False,
                  "usage": {"input_tokens": 10, "cache_read_input_tokens": tokens - 30,
                            "cache_creation_input_tokens": 10, "output_tokens": 10}}))
'''


def fake_engine(root):
    plugin = Path(root) / 'engine/plugins/pstack'
    (plugin / '.claude-plugin').mkdir(parents=True)
    (plugin / '.claude-plugin/plugin.json').write_text('{"name": "pstack"}')
    (plugin / 'skills/poteto-mode').mkdir(parents=True)
    (plugin / 'skills/poteto-mode/SKILL.md').write_text('---\nname: poteto-mode\n---\n')
    return Path(root) / 'engine'


class PilotRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.engine = fake_engine(self.root)
        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        (bin_dir / 'claude').write_text(FAKE)
        (bin_dir / 'claude').chmod((bin_dir / 'claude').stat().st_mode | stat.S_IEXEC)
        self.log = self.root / 'calls.jsonl'
        self.env = patch.dict(os.environ, {'PATH': f'{bin_dir}:{os.environ["PATH"]}', 'FAKE_LOG': str(self.log),
                                           'CLAUDE_CODE_OAUTH_TOKEN': 'test'})
        self.env.start()
        self.results = patch.object(bench, 'RESULTS', self.root / 'results')
        self.results.start()
        # The arms pass on only listed variables; the fake needs its own two.
        self.passing = patch.object(bench, 'PASS_VARS', bench.PASS_VARS + ('FAKE_LOG', 'FAKE_TOKENS'))
        self.passing.start()

    def tearDown(self):
        self.passing.stop()
        self.results.stop()
        self.env.stop()
        self.temp.cleanup()

    def main(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = bench.main(['--engine', str(self.engine), *args])
        return code, out.getvalue()

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_dry_run_is_the_default_and_calls_no_model(self):
        code, out = self.main()
        self.assertEqual(code, 0)
        self.assertEqual(self.calls(), [])
        self.assertIn('6 runs: T1, T2 x plain, pstack, shnitzel x 1; estimate 330,000 tokens', out)
        self.assertIn('dry run: no model was called', out)
        self.assertEqual(out.count('clean'), 3)

    def test_run_needs_a_model(self):
        with self.assertRaises(SystemExit):
            with redirect_stdout(io.StringIO()):
                bench.main(['--engine', str(self.engine), '--run'])

    def test_arms_are_isolated_and_only_shnitzel_has_shnitzel(self):
        before = os.environ.get('CLAUDE_CONFIG_DIR')
        for arm in ('plain', 'pstack', 'shnitzel'):
            env, flags = bench.arm_setup(arm, self.root / 'arms', self.engine)
            ws = bench.workspace(bench.manifest()['tasks'][1], self.root / f'ws-{arm}')
            self.assertEqual(bench.contamination(arm, env, flags, ws), [], arm)
            self.assertTrue(env['HOME'].startswith(str(self.root)))
            self.assertTrue(env['CLAUDE_CONFIG_DIR'].startswith(env['HOME']))
            self.assertTrue(env['SHNITZEL_STATE'].startswith(env['HOME']))  # pilot usage stays out of real data
            self.assertEqual(env['SHNITZEL_CENTRAL'], 'off')
            block = Path(env['CLAUDE_CONFIG_DIR'], 'CLAUDE.md')
            self.assertEqual(block.exists() and bench.install.BEGIN in block.read_text(), arm == 'shnitzel')
            self.assertEqual(bool(flags), arm == 'pstack')
        self.assertEqual(os.environ.get('CLAUDE_CONFIG_DIR'), before)

    def test_a_contaminated_arm_is_caught(self):
        env, flags = bench.arm_setup('plain', self.root / 'arms', self.engine)
        ws = bench.workspace(bench.manifest()['tasks'][0], self.root / 'ws')
        config = Path(env['CLAUDE_CONFIG_DIR'])
        (config / 'CLAUDE.md').write_text('<!-- shnitzel-mode:begin -->\nx\n<!-- shnitzel-mode:end -->\n')
        (config / 'settings.json').write_text('{"hooks": {"Stop": []}}')
        (Path(ws) / 'CLAUDE.md').write_text('project rules')
        found = bench.contamination('plain', dict(env, SHNITZEL_ROUTING='off'), flags, ws)
        self.assertTrue(any('sees shnitzel' in p for p in found), found)
        self.assertIn('plain arm has hooks in settings.json', found)
        self.assertIn('workspace has CLAUDE.md', found)
        self.assertIn('inherited variable SHNITZEL_ROUTING', found)
        env, flags = bench.arm_setup('pstack', self.root / 'arms2', self.engine)
        (Path(env['CLAUDE_CONFIG_DIR']) / 'skills').mkdir()
        (Path(env['CLAUDE_CONFIG_DIR']) / 'skills/shnitzel-mode').symlink_to(ROOT / 'plugins/shnitzel-mode/skills/shnitzel-mode')
        self.assertTrue(any('pstack arm sees shnitzel' in p for p in bench.contamination('pstack', env, flags, ws)))

    def test_a_contaminated_arm_stops_before_any_run(self):
        real = bench.arm_setup

        def dirty(arm, parent, engine, auth=None):
            env, flags = real(arm, parent, engine, auth)
            if arm == 'plain':
                Path(env['CLAUDE_CONFIG_DIR'], 'CLAUDE.md').write_text('use pstack')
            return env, flags
        with patch.object(bench, 'arm_setup', dirty):
            code, out = self.main('--run', '--model', 'test-model')
        self.assertEqual(code, 3)
        self.assertIn('nothing was run', out)
        self.assertEqual([c for c in self.calls() if c['args'] != ['--version']], [])

    def test_gates_are_deterministic(self):
        t1, t2 = bench.manifest()['tasks']
        ws = bench.workspace(t1, self.root / 'g1')
        good = 'It prints "error: inventory file not found: inventory.json" and exits with code 2.'
        self.assertTrue(bench.gates(t1, ws, good)['passed'])
        self.assertFalse(bench.gates(t1, ws, 'It exits with code 2.')['passed'])
        self.assertFalse(bench.gates(t1, ws, 'It says inventory file not found.')['passed'])
        self.assertFalse(bench.gates(t1, ws, good + ' word' * 80)['passed'])
        (ws / 'note.txt').write_text('x')
        self.assertFalse(bench.gates(t1, ws, good)['no_file_changed'])
        ws = bench.workspace(t2, self.root / 'g2')
        self.assertFalse(bench.gates(t2, ws, '')['passed'])               # nothing done
        (ws / 'app.js').write_text((bench.BENCH / 'checks/T2/app.js').read_text())
        self.assertTrue(bench.gates(t2, ws, '')['passed'])
        (ws / 'styles.css').write_text('button {}\n')
        self.assertFalse(bench.gates(t2, ws, '')['nothing_else_changed'])
        ws = bench.workspace(t2, self.root / 'g3')
        (ws / 'app.js').write_text((bench.BENCH / 'checks/T2/app.js').read_text())
        bench.git(ws, 'commit', '-qam', 'fix')
        self.assertFalse(bench.gates(t2, ws, '')['passed'])               # an unrequested commit fails

    def test_a_run_records_what_the_comparison_needs(self):
        code, out = self.main('--run', '--model', 'test-model')
        self.assertEqual(code, 0, out)
        rows = [json.loads(line) for f in (self.root / 'results').glob('pilot-*.jsonl') for line in f.read_text().splitlines()]
        self.assertEqual(sorted((r['task'], r['arm']) for r in rows),
                         sorted((t, a) for t in ('T1', 'T2') for a in ('plain', 'pstack', 'shnitzel')))
        for row in rows:
            for key in ('model', 'claude_version', 'prompt_sha', 'fixture_sha', 'tokens', 'total_tokens', 'usd',
                        'seconds', 'gates', 'tier_mark', 'skills_loaded'):
                self.assertIn(key, row)
            self.assertEqual((row['model'], row['claude_version']), ('test-model', '9.9.9 (Claude Code)'))
            self.assertEqual(row['total_tokens'], 1000)
            self.assertTrue(row['gates']['passed'], row)
        self.assertEqual(len({r['prompt_sha'] for r in rows if r['task'] == 'T2'}), 1)  # same prompt in every arm
        runs = [c for c in self.calls() if c['args'] != ['--version']]
        self.assertTrue(all('--model' in c['args'] and 'test-model' in c['args'] for c in runs))
        self.assertTrue(all(c['state'].startswith(c['home']) for c in runs))
        pstack_runs = [c for c in runs if '--plugin-dir' in c['args']]
        self.assertEqual(len(pstack_runs), 2)

    def test_each_run_reports_only_the_skills_it_opened(self):
        code, out = self.main('--run', '--model', 'test-model', '--arms', 'plain', '--repeats', '2')
        self.assertEqual(code, 0, out)
        rows = [json.loads(line) for f in (self.root / 'results').glob('pilot-*.jsonl') for line in f.read_text().splitlines()]
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertEqual(row['skills_loaded'], ['skill-a' if row['task'] == 'T1' else 'skill-b'], row)
        homes = [c['home'] for c in self.calls() if c['args'] != ['--version']]
        self.assertEqual(len(set(homes)), 4)                               # a fresh home for every run

    def test_only_one_login_is_passed_on_and_its_kind_is_recorded(self):
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'test-key'}):
            code, out = self.main('--run', '--model', 'test-model', '--arms', 'plain', '--tasks', 'T2')
            self.assertEqual(code, 0, out)
            code, out = self.main('--run', '--model', 'test-model', '--arms', 'plain', '--tasks', 'T2', '--auth', 'api_key')
            self.assertEqual(code, 0, out)
        runs = [c for c in self.calls() if c['args'] != ['--version']]
        self.assertEqual([c['logins'] for c in runs], [['CLAUDE_CODE_OAUTH_TOKEN'], ['ANTHROPIC_API_KEY']])
        rows = [json.loads(line) for f in sorted((self.root / 'results').glob('pilot-*.jsonl')) for line in f.read_text().splitlines()]
        self.assertEqual(sorted(r['auth'] for r in rows), ['api_key', 'oauth_token'])
        self.assertNotIn('test-key', ''.join(f.read_text() for f in (self.root / 'results').glob('*')))

    def test_rules_in_a_folder_above_the_workspace_are_caught(self):
        env, flags = bench.arm_setup('plain', self.root / 'arms', self.engine)
        parent = self.root / 'outer'
        parent.mkdir()
        (parent / 'CLAUDE.md').write_text('house rules')
        ws = bench.workspace(bench.manifest()['tasks'][0], parent / 'inner')
        found = bench.contamination('plain', env, flags, ws)
        self.assertTrue(any('CLAUDE.md above the workspace' in p for p in found), found)

    def test_the_budget_stops_before_a_run_that_could_pass_it(self):
        with patch.dict(os.environ, {'FAKE_TOKENS': '60000'}):
            code, out = self.main('--run', '--model', 'test-model', '--budget', '150000')
        self.assertEqual(code, 0)
        self.assertIn('budget stop', out)
        self.assertEqual(len([c for c in self.calls() if c['args'] != ['--version']]), 2)

    def test_fixtures_hold_no_rules_that_would_steer_an_arm(self):
        for task in bench.manifest()['tasks']:
            names = {p.name for p in (bench.BENCH / task['fixture']).rglob('*')}
            self.assertFalse(names & {'CLAUDE.md', 'AGENTS.md', '.claude', '.mcp.json'})
        # The T1 answer the gate expects is what the fixture really does.
        done = subprocess.run(['python3', '-m', 'invcli', 'report', 'missing.json'], capture_output=True, text=True,
                              cwd=bench.BENCH / 'fixtures/T1')
        self.assertEqual(done.returncode, 2)
        self.assertIn('inventory file not found', done.stderr)


if __name__ == '__main__':
    unittest.main()
