import concurrent.futures
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))
import budget
import digest
import install
import upstream


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'budget.sqlite'
        self.ledger = budget.BudgetLedger(self.path)
        self.addCleanup(self.ledger.db.close)

    def test_concurrent_reservations_share_budget(self):
        self.ledger.create('task', max_tokens=100)
        def reserve(_):
            ledger = budget.BudgetLedger(self.path)
            try:
                ledger.reserve('task', 30, 30)
                return True
            except ValueError:
                return False
            finally:
                ledger.db.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(reserve, range(4))), 1)
        self.assertEqual(self.ledger.status('task')['committed_tokens'], 60)

    def test_settle_returns_unused_and_incomplete_blocks(self):
        self.ledger.create('task', 100, '0.03')
        first = self.ledger.reserve('task', 20, 30, '0.02')
        self.ledger.settle(first, 20, 10, '0.01')
        second = self.ledger.reserve('task', 30, 20, '0.02')
        self.ledger.settle(second, 30, 5, '0.01', complete=False)
        self.assertTrue(self.ledger.status('task')['blocked'])
        with self.assertRaises(ValueError):
            self.ledger.reserve('task', 1, 1, '0')

    def test_unknown_usage_keeps_reservation_and_blocks(self):
        self.ledger.create('task', 100)
        held = self.ledger.reserve('task', 10, 20)
        with self.assertRaises(ValueError):
            self.ledger.settle(held)
        self.assertEqual(self.ledger.status('task')['committed_tokens'], 30)
        self.assertTrue(self.ledger.status('task')['blocked'])

    def test_overshoot_blocks_and_double_settlement_rejected(self):
        self.ledger.create('task', 100)
        held = self.ledger.reserve('task', 10, 20)
        with self.assertRaises(ValueError):
            self.ledger.settle(held, 10, 21)
        self.assertTrue(self.ledger.status('task')['blocked'])
        self.ledger.create('other', 100)
        held = self.ledger.reserve('other', 10, 20)
        self.ledger.settle(held, 10, 10)
        with self.assertRaises(ValueError):
            self.ledger.settle(held, 10, 10)

    def test_unknown_cost_cannot_reserve_dollar_budget(self):
        self.ledger.create('task', max_cost_usd='0.01')
        with self.assertRaises(ValueError):
            self.ledger.reserve('task', 1, 1)

    def test_native_hard_cap_requests_fail_before_execution(self):
        for runtime in ['claude', 'codex', 'cowork', 'gemini', 'local']:
            self.assertFalse(budget.preflight(runtime, 'interactive', 100)['allowed'])
            self.assertTrue(budget.preflight(runtime, 'interactive')['allowed'])

    def test_normalization_preserves_unknown_and_avoids_double_counting(self):
        self.assertIsNone(budget.normalize('cowork', {})['total_tokens'])
        raw = {'usage': {'input_tokens': 100, 'cached_input_tokens': 60, 'output_tokens': 20}}
        self.assertEqual(budget.normalize('codex', raw)['total_tokens'], 120)
        raw['usage'].update(cache_read_input_tokens=30, cache_creation_input_tokens=10)
        self.assertEqual(budget.normalize('claude', raw)['total_tokens'], 160)
        self.assertEqual(budget.normalize('gemini', {'stats': {'models': {'m': {'tokens': {'prompt': 10, 'candidates': 5, 'thoughts': 2}}}}})['total_tokens'], 17)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='shnitzel home ')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.env = patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(self.home / '.claude'), 'CODEX_HOME': str(self.home / '.codex')})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_dry_run_no_files(self):
        install.install(self.home, ['claude', 'codex'])
        self.assertEqual(list(self.home.iterdir()), [])

    def test_idempotency_preserves_rules_and_user_model_choices(self):
        rules = self.home / '.claude/CLAUDE.md'
        rules.parent.mkdir()
        rules.write_text('Personal instructions\n')
        sheet = rules.parent / 'pstack-models.md'
        sheet.write_text('judgment and prose: chosen-model\nsession hook: on\n')
        install.install(self.home, ['claude'], apply=True)
        result = install.install(self.home, ['claude'], apply=True)
        self.assertEqual(result['writes'], [])
        self.assertEqual(result['links'], {})
        self.assertIn('chosen-model', sheet.read_text())
        self.assertIn('session hook: off', sheet.read_text())
        rules.write_text(rules.read_text() + 'Later unrelated rule\n')
        install.install(self.home, ['claude'], apply=True, uninstall=True)
        self.assertIn('Personal instructions', rules.read_text())
        self.assertIn('Later unrelated rule', rules.read_text())
        self.assertNotIn(install.BEGIN, rules.read_text())
        self.assertEqual(sheet.read_text(), 'judgment and prose: chosen-model\nsession hook: on\n')

    def test_existing_sheet_gains_missing_roles_without_changing_choices(self):
        sheet = self.home / '.claude/pstack-models.md'
        sheet.parent.mkdir()
        lines = [r + ': chosen-model' for r in install.ROLES if r not in ('thermos reviewers', 'no-comments reviewer')]
        lines += [p + ': chosen-model, other-model' for p in install.PANELS]
        original = '\n'.join(lines) + '\n'
        sheet.write_text(original)
        install.install(self.home, ['claude'], apply=True)
        text = sheet.read_text()
        self.assertIn('thermos reviewers: inherit-parent\n', text)
        self.assertIn('no-comments reviewer: inherit-parent\n', text)
        self.assertNotIn('feature, refactoring: inherit-parent', text)
        self.assertEqual(text.count('arena runners:'), 1)
        self.assertTrue(text.startswith(original))
        self.assertEqual(install.install(self.home, ['claude'], apply=True)['writes'], [])
        install.install(self.home, ['claude'], apply=True, uninstall=True)
        self.assertEqual(sheet.read_text(), original)

    def test_collision_does_not_partially_modify_rules(self):
        collision = self.home / '.agents/skills/shnitzel-mode'
        collision.mkdir(parents=True)
        (collision / 'SKILL.md').write_text('owned by somebody else')
        with self.assertRaisesRegex(ValueError, 'collision'):
            install.install(self.home, ['codex'], apply=True)
        self.assertFalse((self.home / '.codex').exists())
        self.assertTrue(collision.exists())

    def test_uninstall_does_not_delete_foreign_link_or_other_runtime(self):
        install.install(self.home, ['claude', 'codex'], apply=True)
        link = self.home / '.agents/skills/shnitzel-mode'
        install.install(self.home, ['codex'], apply=True, uninstall=True)
        self.assertTrue(link.is_symlink())
        link.unlink()
        link.symlink_to(self.home / 'foreign')
        install.install(self.home, ['claude'], apply=True, uninstall=True)
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.readlink(link), str(self.home / 'foreign'))

    def test_modified_model_sheet_blocks_uninstall_before_any_write(self):
        install.install(self.home, ['codex'], apply=True)
        sheet = self.home / '.codex/pstack-models.md'
        sheet.write_text(sheet.read_text() + 'custom: new\n')
        with self.assertRaisesRegex(ValueError, 'model sheet changed'):
            install.install(self.home, ['codex'], apply=True, uninstall=True)
        self.assertIn(install.BEGIN, (self.home / '.codex/AGENTS.md').read_text())

    def test_marked_block_updates_instead_of_duplicate(self):
        old = 'Keep\n' + install.BEGIN + '\nold policy\n' + install.END + '\nOther\n'
        updated = install.block(old, 'new policy')
        self.assertNotIn('old policy', updated)
        self.assertEqual(updated.count(install.BEGIN), 1)
        self.assertIn('Other', updated)

    def test_native_discovery_roots_and_partial_uninstall(self):
        install.install(self.home, ['claude', 'gemini'], apply=True)
        claude = self.home / '.claude/skills/shnitzel-mode'
        gemini = self.home / '.gemini/skills/shnitzel-mode'
        shared = self.home / '.agents/skills/shnitzel-mode'
        self.assertTrue(claude.is_symlink())
        self.assertTrue(gemini.is_symlink())
        install.install(self.home, ['claude'], apply=True, uninstall=True)
        self.assertFalse(claude.is_symlink())
        self.assertTrue(gemini.is_symlink())
        self.assertTrue(shared.is_symlink())

    def test_two_local_projects_do_not_lose_shared_links(self):
        first, second = self.home / 'first', self.home / 'second'
        install.install(self.home, ['local'], apply=True, local_root=first)
        install.install(self.home, ['local'], apply=True, local_root=second)
        install.install(self.home, ['local'], apply=True, uninstall=True, local_root=first)
        self.assertTrue((self.home / '.agents/skills/shnitzel-mode').is_symlink())
        self.assertIn(install.BEGIN, (second / 'AGENTS.md').read_text())


    def test_cursor_links_only_the_plugin_folder(self):
        install.install(self.home, ['cursor'])
        self.assertEqual(list(self.home.iterdir()), [])
        install.install(self.home, ['cursor'], apply=True)
        link = self.home / '.cursor/plugins/local/shnitzel-mode'
        self.assertEqual(os.readlink(link), str(install.CURSOR_PLUGIN))
        self.assertFalse((self.home / '.agents/skills').exists())
        self.assertFalse((self.home / '.cursor/rules').exists())
        again = install.install(self.home, ['cursor'], apply=True)
        self.assertEqual((again['writes'], again['links']), ([], {}))

    def test_cursor_refuses_a_foreign_plugin(self):
        foreign = self.home / '.cursor/plugins/local/shnitzel-mode'
        foreign.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, 'plugin collision'):
            install.install(self.home, ['cursor'], apply=True)
        self.assertTrue(foreign.is_dir() and not foreign.is_symlink())

    def test_cursor_uninstall_leaves_other_runtimes_and_foreign_links(self):
        install.install(self.home, ['claude', 'cursor'], apply=True)
        link = self.home / '.cursor/plugins/local/shnitzel-mode'
        install.install(self.home, ['cursor'], apply=True, uninstall=True)
        self.assertFalse(link.is_symlink())
        self.assertTrue((self.home / '.claude/skills/shnitzel-mode').is_symlink())
        self.assertIn(install.BEGIN, (self.home / '.claude/CLAUDE.md').read_text())
        link.symlink_to(self.home / 'foreign')
        install.install(self.home, ['cursor'], apply=True, uninstall=True)
        self.assertEqual(os.readlink(link), str(self.home / 'foreign'))

    def test_cursor_rule_is_the_installer_admission(self):
        self.assertEqual(install.CURSOR_RULE.read_text(), install.cursor_rule())
        install.install(self.home, ['claude'], apply=True)
        block = (self.home / '.claude/CLAUDE.md').read_text()
        shared = install.admission('', '', '').split('\n')[0]
        self.assertIn(shared, block)
        self.assertIn(shared, install.cursor_rule())

    def test_every_always_on_text_asks_for_the_tier_mark_the_report_reads(self):
        # Focused work never opens the router, so the mark is the only record of the choice.
        texts = {'claude block': install.admission('', '', ''), 'cursor rule': install.cursor_rule(),
                 'routing hook': (ROOT / 'plugins/shnitzel-mode/hooks/session-start-context.md').read_text()}
        for where, text in texts.items():
            self.assertIn('`Shnitzel tier: <direct|focused|standard|deep>`', text, where)
            self.assertIn('rather than only answer', text, where)
            # The mark must never land in output a program reads or the user publishes.
            for kept_out in ('files', 'commits', 'messages you send', 'JSON or schema output', 'one-shot run'):
                self.assertIn(kept_out, text, where)
        skill = (ROOT / 'plugins/shnitzel-mode/skills/shnitzel-mode/SKILL.md').read_text()
        self.assertIn('never in a file, commit, message you send, JSON or schema output', skill)
        for tier in ('direct', 'focused', 'standard', 'deep'):
            self.assertEqual(usage.TIER_MARK.search(f'Shnitzel tier: {tier}').group(1), tier)

class DoctorTests(unittest.TestCase):
    def run_doctor(self, sheet_text=None):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            (repo / 'sub').mkdir()
            if sheet_text is not None:
                (repo / '.claude').mkdir()
                (repo / '.claude/pstack-models.md').write_text(sheet_text)
            result = subprocess.run([sys.executable, str(ROOT / 'bin/doctor.py')], cwd=repo / 'sub', check=True,
                                    capture_output=True, text=True, env=dict(os.environ, HOME=temp))
            return json.loads(result.stdout)['runtimes']['claude']

    def test_project_sheet_without_hook_off_is_reported(self):
        claude = self.run_doctor('# pstack model configuration\r\nsession hook: on\r\n')
        self.assertTrue(claude['project_sheet'].endswith('.claude/pstack-models.md'))
        self.assertFalse(claude['project_sheet_hook_off'])

    def test_project_sheet_with_hook_off_and_no_sheet(self):
        self.assertTrue(self.run_doctor('\ufeffsession hook: off\r\n')['project_sheet_hook_off'])
        self.assertNotIn('project_sheet', self.run_doctor())

    def test_project_sheet_stray_carriage_returns_keep_pstack_hook_on(self):
        # pstack's read-sheet.sh drops only the one CR before an LF (port v0.9.178).
        self.assertFalse(self.run_doctor('session hook: off\r')['project_sheet_hook_off'])
        self.assertFalse(self.run_doctor('session hook: off\r\r\n')['project_sheet_hook_off'])
        self.assertTrue(self.run_doctor('session hook: off')['project_sheet_hook_off'])


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / 'bin'
        self.bin.mkdir()
        self.config = self.home / 'watch.conf'
        self.config.write_text('REPOS="example/demo"\nCHECK_SECURITY=0\n')
        self.env = dict(os.environ, HOME=str(self.home), PATH=str(self.bin) + os.pathsep + os.environ['PATH'])

    def gh(self, check='pending', unavailable=False):
        fake = self.bin / 'gh'
        fake.write_text('''#!/usr/bin/env python3
import json,sys
args=sys.argv[1:]
if UNAVAILABLE: sys.exit(1)
if args[:2]==['run','list']:
 print('[]')
elif args[:2]==['pr','list']:
 c = CHECK
 checks=[] if c=='missing' else [{'status':'COMPLETED' if c=='success' else 'IN_PROGRESS','conclusion':'SUCCESS' if c=='success' else None}]
 print(json.dumps([{'number':1,'title':'demo','url':'https://example.test/pr','updatedAt':'2099-01-01T00:00:00Z','isDraft':False,'mergeStateStatus':'CLEAN','reviewDecision':'APPROVED','headRefOid':'abc','statusCheckRollup':checks}]))
elif args[:2]==['api','graphql']:
 print('{"data":{"repository":{"pullRequest":{"reviewThreads":{"nodes":[]}}}}}')
else: print('[]')
'''.replace('UNAVAILABLE', repr(unavailable)).replace('CHECK', repr(check)))
        fake.chmod(0o755)

    def collect(self):
        result = subprocess.run([str(ROOT / 'bin/gh-collect.sh'), '--config', str(self.config), '--all', '--no-state'], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_pending_and_missing_checks_never_green(self):
        for status in ['pending', 'missing']:
            self.gh(status)
            result = self.collect()
            self.assertNotIn('my_pr_ready', [i['kind'] for i in result['items']])
        self.assertFalse((self.home / '.agents/watch-state.json').exists())

    def test_completed_success_is_ready(self):
        self.gh('success')
        self.assertIn('my_pr_ready', [i['kind'] for i in self.collect()['items']])

    def test_api_failure_is_incomplete(self):
        self.gh(unavailable=True)
        self.assertEqual(self.collect()['coverage']['status'], 'incomplete')

    def test_failed_or_malformed_collector_is_not_empty_healthy(self):
        collector = self.bin / 'feature-scan.sh'
        collector.write_text('#!/bin/sh\nprintf broken\n')
        collector.chmod(0o755)
        items, coverage, _ = digest.collect('feature-scan', [], self.bin)
        self.assertEqual(items[0]['kind'], 'collector_unavailable')
        self.assertEqual(coverage['status'], 'unavailable')

    def test_sealed_vault_exit_two_still_reports_sealed(self):
        vault = self.bin / 'vault'
        vault.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"sealed":true}\'\nexit 2\n')
        vault.chmod(0o755)
        self.config.write_text('DOMAINS="vault"\n')
        result = subprocess.run([str(ROOT / 'bin/domain-scan.sh'), '--config', str(self.config), '--coverage'], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertIn('vault_sealed', [i['kind'] for i in data['items']])
        self.assertEqual(data['coverage']['status'], 'observed')

    def test_invalid_vault_schema_is_not_healthy(self):
        vault = self.bin / 'vault'
        vault.write_text("#!/bin/sh\nprintf '%s\\n' '{}'\n")
        vault.chmod(0o755)
        self.config.write_text('DOMAINS="vault"\n')
        result = subprocess.run([str(ROOT / 'bin/domain-scan.sh'), '--config', str(self.config), '--coverage'], env=self.env, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout)['coverage']['status'], 'incomplete')


class CoworkPackageTests(unittest.TestCase):
    def test_payload_is_self_contained_and_preserves_previous(self):
        spec = importlib.util.spec_from_file_location('cowork_package', ROOT / 'bin/cowork-package.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            engine = temp / 'engine'
            skill = engine / 'plugins/pstack/skills/demo/SKILL.md'
            skill.parent.mkdir(parents=True)
            skill.write_text('Demo skill')
            (engine / 'shnitzel-manifest.json').write_text('{}')
            output = temp / 'cowork'
            module.package(output, engine)
            self.assertEqual((output / 'plugins/pstack/skills/demo/SKILL.md').read_text(), 'Demo skill')
            self.assertFalse(any(p.is_symlink() for p in output.rglob('*')))
            self.assertIn('No host-home paths', (output / 'START.md').read_text())
            module.package(output, engine)
            self.assertTrue((temp / 'cowork.previous/.shnitzel-owned').exists())

    def test_foreign_destination_is_never_replaced(self):
        spec = importlib.util.spec_from_file_location('cowork_package', ROOT / 'bin/cowork-package.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / 'user-folder'
            destination.mkdir()
            (destination / 'user.txt').write_text('keep')
            with self.assertRaises(ValueError):
                module.package(destination, Path(temp) / 'missing-engine')
            self.assertEqual((destination / 'user.txt').read_text(), 'keep')


class UpstreamTests(unittest.TestCase):
    def test_unresolved_conflict_blocks_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            candidate = Path(temp)
            path = candidate / 'plugins/pstack/skills/demo/SKILL.md'
            path.parent.mkdir(parents=True)
            path.write_text('<<<<<<< local\nconflict\n=======\nupstream\n>>>>>>> upstream\n')
            with self.assertRaisesRegex(ValueError, 'unresolved conflict'):
                upstream.validate(candidate)

    def test_activation_and_rollback_preserve_old_engine(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp)
            old, new = state / 'old', state / 'new'
            old.mkdir(); new.mkdir()
            upstream.activate(old, state)
            upstream.activate(new, state)
            self.assertEqual((state / 'previous').resolve(), old.resolve())
            self.assertTrue(old.exists())
            previous = (state / 'previous').resolve()
            upstream.activate(previous, state)
            self.assertEqual((state / 'active').resolve(), old.resolve())
            self.assertEqual((state / 'previous').resolve(), new.resolve())


class SourceFallbackTests(unittest.TestCase):
    """A host that refuses codeload still builds from the pinned commit over git."""

    def test_refused_download_falls_back_to_git(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            repo = temp / 'remote' / 'owner' / 'repo.git'
            work = temp / 'work'
            run = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
            run('git', 'init', '-q', str(work))
            (work / 'pstack' / 'skills').mkdir(parents=True)
            (work / 'pstack' / 'skills' / 'a.md').write_text('pinned\n')
            (work / 'other.txt').write_text('x\n')
            run('git', 'add', '-A', cwd=work)
            run('git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'tree', cwd=work)
            sha = run('git', 'rev-parse', 'HEAD', cwd=work)
            repo.parent.mkdir(parents=True)
            run('git', 'clone', '-q', '--bare', str(work), str(repo))
            run('git', 'config', 'uploadpack.allowAnySHA1InWant', 'true', cwd=repo)
            refused = urllib.error.HTTPError('https://codeload.github.com', 403, 'Forbidden', {}, None)
            with patch.dict(os.environ, {'SHNITZEL_GIT_BASE': 'file://' + str(temp / 'remote')}), \
                    patch('urllib.request.urlopen', side_effect=refused):
                dest = upstream.snapshot('owner/repo', sha, temp / 'cache', 'pstack')
            self.assertEqual((dest / 'pstack' / 'skills' / 'a.md').read_text(), 'pinned\n')
            self.assertFalse((dest / 'other.txt').exists())
            self.assertEqual((dest / '.complete').read_text().strip(), sha)


class EarlyAdoptionTests(unittest.TestCase):
    REL = 'skills/demo/SKILL.md'
    TEXT = 'Read `.cursor/rules/**` and `.cursor/skills/**`.\n'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.base, self.latest, self.early, self.work = (root / name for name in ['base', 'latest', 'early', 'work'])
        for path in [self.base, self.latest, self.work]:
            path.mkdir()
        (self.latest / 'plugin.json').write_text('{}')
        self.write(self.early, self.TEXT)
        self.registry = root / 'early-adoptions.json'
        self.register(hashlib.sha256(self.TEXT.encode()).hexdigest())
        patcher = patch.object(upstream, 'snapshot', side_effect=self.fake_snapshot)
        self.snapshot = patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, root, text):
        path = root / self.REL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def fake_snapshot(self, repo, sha, cache, prefix=None):
        holder = Path(self.temp.name) / 'snap'
        if not holder.exists():
            shutil.copytree(self.early, holder / 'pstack')
        return holder

    def register(self, sha256, pattern='`.cursor/rules/**`'):
        self.registry.write_text(json.dumps([{
            'name': 'demo', 'original_version': '9.9.9', 'original_sha': 'a' * 40, 'paths': [self.REL],
            'sha256': {self.REL: sha256},
            'substitutions': [{'pattern': pattern, 'replacement': '`.claude/rules/**`'}]}]))

    def run_overlay(self):
        return upstream.early_adoptions(self.base, self.latest, Path(self.temp.name) / 'cache', self.work, self.registry)

    def test_early_file_is_added_with_shnitzel_rules(self):
        tree, records = self.run_overlay()
        self.assertEqual(records[0]['status'], 'early')
        self.assertEqual((tree / self.REL).read_text(), 'Read `.claude/rules/**` and `.cursor/skills/**`.\n')
        self.assertTrue((tree / 'plugin.json').is_file())
        self.assertFalse((self.latest / self.REL).exists())

    def test_changed_early_source_is_refused(self):
        self.register('0' * 64)
        with self.assertRaisesRegex(ValueError, 'source changed'):
            self.run_overlay()

    def test_rule_that_matches_nothing_is_refused(self):
        self.register(hashlib.sha256(self.TEXT.encode()).hexdigest(), pattern='`.cursor/hooks/**`')
        with self.assertRaisesRegex(ValueError, 'matches nothing'):
            self.run_overlay()

    def test_selected_original_is_bridged_without_touching_the_cache(self):
        newer = 'Newer: `.cursor/rules/**`\n'
        self.write(self.latest, newer)
        tree, records = self.run_overlay()
        self.assertEqual(records[0]['status'], 'bridged')
        self.assertEqual((tree / self.REL).read_text(), 'Newer: `.claude/rules/**`\n')
        self.assertEqual((self.latest / self.REL).read_text(), newer)
        self.snapshot.assert_not_called()

    def test_entry_retires_once_the_port_pin_carries_it(self):
        self.write(self.base, self.TEXT)
        self.write(self.latest, self.TEXT)
        tree, records = self.run_overlay()
        self.assertEqual(records[0]['status'], 'retired')
        self.assertEqual((tree / self.REL).read_text(), self.TEXT)

    def test_shipped_registry_is_pinned_and_maps_away_from_cursor(self):
        for entry in json.loads((ROOT / 'patches/upstream/early-adoptions.json').read_text()):
            self.assertRegex(entry['original_sha'], r'^[0-9a-f]{40}$')
            self.assertEqual(sorted(entry['sha256']), sorted(entry['paths']))
            for rule in entry['substitutions']:
                self.assertIn('.cursor/', rule['pattern'])
                self.assertNotIn('.cursor/', rule['replacement'])


class BootstrapTests(unittest.TestCase):
    PLUGIN = ROOT / 'plugins/shnitzel-mode'
    SCRIPT = 'scripts/bootstrap.sh'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.version = json.loads((self.PLUGIN / '.claude-plugin/plugin.json').read_text())['version']
        # A marketplace install is the plugin folder alone, with no checkout around it.
        self.alone = self.base / 'cache/shnitzel-mode'
        shutil.copytree(self.PLUGIN, self.alone)
        self.home = self.base / 'dist'

    def run_bootstrap(self, plugin, *args, **env):
        return subprocess.run(['bash', str(plugin / self.SCRIPT), *args], capture_output=True, text=True,
                              env={**os.environ, 'SHNITZEL_DIST_HOME': str(self.home), **env})

    def fake_dist(self, root, version):
        dist = root
        for name in ['install.sh', 'bin/doctor.py', 'config/upstream-lock.json']:
            (dist / name).parent.mkdir(parents=True, exist_ok=True)
            (dist / name).write_text('')
        manifest = dist / 'plugins/shnitzel-mode/.claude-plugin/plugin.json'
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps({'name': 'shnitzel-mode', 'version': version}))
        return dist

    def tagged_repo(self, version):
        repo = self.base / 'origin'
        self.fake_dist(repo, version)
        git = ['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t']
        for cmd in [['init', '-q'], ['add', '-A'], ['commit', '-qm', 'release'], ['tag', 'shnitzel-mode--v' + self.version]]:
            subprocess.run(git + cmd, check=True, capture_output=True)
        return repo

    def test_checkout_resolves_without_network(self):
        result = self.run_bootstrap(self.PLUGIN, '--print')
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual((report['source'], Path(report['dist'])), ('checkout', ROOT))

    def test_marketplace_install_without_distribution_reports_missing(self):
        result = self.run_bootstrap(self.alone, '--print')
        self.assertEqual(result.returncode, 4)
        self.assertFalse(self.home.exists())

    def test_cached_distribution_is_reused(self):
        dist = self.fake_dist(self.home / self.version, self.version)
        report = json.loads(self.run_bootstrap(self.alone, '--print').stdout)
        self.assertEqual((report['source'], Path(report['dist'])), ('cached', dist))

    def test_fetches_the_tag_matching_the_plugin_version(self):
        repo = self.tagged_repo(self.version)
        result = self.run_bootstrap(self.alone, SHNITZEL_REPO=str(repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['source'], 'fetched')
        self.assertTrue((Path(report['dist']) / 'install.sh').is_file())
        self.assertFalse((self.home / self.version / '.git').exists())
        self.assertEqual(json.loads(self.run_bootstrap(self.alone, '--print').stdout)['source'], 'cached')

    def test_refuses_a_tag_holding_another_version(self):
        repo = self.tagged_repo('0.0.1')
        result = self.run_bootstrap(self.alone, SHNITZEL_REPO=str(repo))
        self.assertEqual(result.returncode, 5)
        self.assertFalse((self.home / self.version).exists())


class ManifestTests(unittest.TestCase):
    def test_every_manifest_and_marketplace_entry_agree_on_version(self):
        plugin = ROOT / 'plugins/shnitzel-mode'
        versions = {str(path): json.loads(path.read_text())['version']
                    for path in [plugin / '.claude-plugin/plugin.json', plugin / '.codex-plugin/plugin.json',
                                 plugin / '.cursor-plugin/plugin.json', ROOT / 'gemini-extension.json']}
        for catalog in [ROOT]:
            for path in [catalog / '.claude-plugin/marketplace.json', catalog / '.agents/plugins/marketplace.json']:
                if path.exists():
                    entry = next(p for p in json.loads(path.read_text())['plugins'] if p['name'] == 'shnitzel-mode')
                    versions[str(path)] = entry['version']
        self.assertEqual(len(set(versions.values())), 1, versions)


    def test_gemini_extension_finds_the_skills_and_the_routing_text(self):
        """`gemini extensions install <repo>` reads gemini-extension.json and skills/ at the repository root."""
        manifest = json.loads((ROOT / 'gemini-extension.json').read_text())
        self.assertEqual(manifest['name'], 'shnitzel-mode')
        self.assertLessEqual(set(manifest), {'name', 'version', 'description', 'contextFileName'})
        self.assertTrue((ROOT / manifest['contextFileName']).is_file())
        skills = ROOT / 'skills'
        self.assertTrue(skills.is_symlink())
        self.assertEqual(skills.resolve(), (ROOT / 'plugins/shnitzel-mode/skills').resolve())
        self.assertTrue((skills / 'shnitzel-mode/SKILL.md').is_file())

    def test_marketplace_install_brings_the_locked_pstack(self):
        """One-step Claude Code install: pstack comes as a dependency, pinned to the release the lock tests."""
        lock = json.loads((ROOT / 'config/upstream-lock.json').read_text())
        market = json.loads((ROOT / '.claude-plugin/marketplace.json').read_text())
        pstack = next(p for p in market['plugins'] if p['name'] == 'pstack')
        self.assertEqual(pstack['source']['source'], 'git-subdir')
        self.assertEqual(pstack['source']['url'], f"https://github.com/{lock['port']['repository']}.git")
        self.assertEqual(pstack['source']['path'], 'plugins/pstack')
        self.assertEqual(pstack['source']['ref'], lock['port']['tag'])
        self.assertEqual(pstack['source']['sha'], lock['port']['sha'])
        manifest = json.loads((ROOT / 'plugins/shnitzel-mode/.claude-plugin/plugin.json').read_text())
        self.assertIn('pstack', manifest['dependencies'])
        self.assertNotIn('allowCrossMarketplaceDependenciesOn', market)
        commands = [h['command'] for e in manifest['hooks']['SessionStart'] for h in e['hooks']]
        self.assertTrue(any('scripts/routing.py' in c for c in commands))
        # Codex and Cursor manifests carry no hooks (OpenAI's directory refuses lifecycle hooks).
        for name in ('.codex-plugin', '.cursor-plugin'):
            self.assertNotIn('hooks', json.loads((ROOT / 'plugins/shnitzel-mode' / name / 'plugin.json').read_text()))

    def test_upstream_sync_repins_the_marketplace_pstack(self):
        spec = importlib.util.spec_from_file_location('upstream_sync', ROOT / 'bin/upstream-sync.py')
        sync = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sync)
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / 'marketplace.json'
            copy.write_text((ROOT / '.claude-plugin/marketplace.json').read_text())
            with patch.object(sync, 'MARKETPLACE', copy):
                sync.pin_marketplace({'port': {'tag': 'v9.9.9', 'sha': 'a' * 40}})
            pstack = next(p for p in json.loads(copy.read_text())['plugins'] if p['name'] == 'pstack')
            self.assertEqual((pstack['source']['ref'], pstack['source']['sha']), ('v9.9.9', 'a' * 40))

    def test_routing_hook_stays_silent_when_claude_md_has_the_block_or_it_is_off(self):
        spec = importlib.util.spec_from_file_location('shnitzel_routing', ROOT / 'plugins/shnitzel-mode/scripts/routing.py')
        routing = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(routing)
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            env = {'SHNITZEL_STATE': str(home / 'state')}
            self.assertIn('Shnitzel admission comes first', routing.context(env, home))
            self.assertEqual(routing.context(dict(env, SHNITZEL_ROUTING='off'), home), '')
            (home / '.claude').mkdir()
            (home / '.claude/CLAUDE.md').write_text('mine\n<!-- shnitzel-mode:begin -->\nx\n<!-- shnitzel-mode:end -->\n')
            self.assertEqual(routing.context(env, home), '')
            (home / '.claude/CLAUDE.md').write_text('mine\n')
            (home / 'state').mkdir()
            (home / 'state/routing.off').touch()
            self.assertEqual(routing.context(env, home), '')

    def test_upstream_workflow_adopts_on_main_and_never_stalls_silently(self):
        workflow = (ROOT / '.github/workflows/upstream.yml').read_text()
        self.assertIn('git push -q origin HEAD:main', workflow)
        self.assertIn('gh workflow run release.yml --ref main', workflow)  # token pushes start no workflows
        self.assertIn("vars.UPSTREAM_ADOPT != 'pr'", workflow)           # an owner can ask for PRs instead
        self.assertIn("steps.adopt.outputs.adopted == 'false'", workflow)  # protected main falls back to a PR
        self.assertIn('if: failure() && env.DRY', workflow)               # a blocked run opens one issue
        self.assertIn('Upstream adoption blocked', workflow)

    def test_upstream_workflow_runs_often_and_after_a_pipeline_fix_without_looping(self):
        workflow = (ROOT / '.github/workflows/upstream.yml').read_text()
        self.assertIn("cron: '13 2,8,14,20 * * *'", workflow)               # four times a day, every day
        self.assertNotIn('branches-ignore: [main]', workflow)                # a merged fix on main runs for real
        self.assertIn("github.event_name == 'push' && github.ref != 'refs/heads/main'", workflow)
        paths = workflow.split('paths:')[1].split('\n')[0]
        self.assertNotIn('upstream-lock', paths)                             # the adoption commit cannot retrigger
        self.assertIn('cancel-in-progress: false', workflow)                 # runs on main queue, never overlap
        self.assertIn('git rebase -q origin/main', workflow)                 # a release commit on main does not stall adoption
        self.assertIn('startswith("Upstream adoption blocked:")', workflow)  # one issue per failure streak
        self.assertIn("if: steps.adopt.outputs.adopted == 'true'", workflow) # and it closes on the next adoption

    def test_cursor_manifest_and_marketplaces_resolve(self):
        plugin = ROOT / 'plugins/shnitzel-mode'
        manifest = json.loads((plugin / '.cursor-plugin/plugin.json').read_text())
        self.assertEqual(manifest['name'], 'shnitzel-mode')
        # Skills appear in Cursor's / menu, so no duplicate commands; the hook stays Claude Code only.
        self.assertFalse({'commands', 'hooks', 'mcpServers'} & set(manifest))
        for key in ('skills', 'agents', 'rules'):
            self.assertTrue((plugin / manifest[key]).is_dir(), key)
        self.assertFalse((plugin / 'hooks/hooks.json').exists())
        rule = (plugin / 'rules/shnitzel-mode.mdc').read_text()
        self.assertTrue(rule.startswith('---\n') and '\nalwaysApply: true\n' in rule.split('---')[1])
        for catalog in [ROOT]:
            entry = next(p for p in json.loads((catalog / '.cursor-plugin/marketplace.json').read_text())['plugins']
                         if p['name'] == 'shnitzel-mode')
            # Cursor's schema allows only these keys on an entry; the version lives in plugin.json.
            self.assertLessEqual(set(entry), {'name', 'source', 'description', 'minClientVersions'})
            self.assertEqual((catalog / entry['source']).resolve(), plugin.resolve())


def load_usage():
    spec = importlib.util.spec_from_file_location('shnitzel_usage', ROOT / 'plugins/shnitzel-mode/scripts/usage.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


usage = load_usage()


def line(**entry):
    return json.dumps(entry) + '\n'


def turn(mid, out, text=None, tools=(), cache_read=0, model='claude-opus-5-5'):
    content = ([{'type': 'text', 'text': text}] if text else []) + [
        {'type': 'tool_use', 'id': 't' + mid, 'name': name, 'input': data} for name, data in tools]
    return line(type='assistant', timestamp='2026-11-17T10:00:00Z', message={
        'id': mid, 'model': model, 'content': content,
        'usage': {'input_tokens': 10, 'cache_read_input_tokens': cache_read, 'cache_creation_input_tokens': 100,
                  'cache_creation': {'ephemeral_5m_input_tokens': 0, 'ephemeral_1h_input_tokens': 100}, 'output_tokens': out}})


def tool_result(mid, error=False):
    return line(type='user', message={'role': 'user', 'content': [
        {'type': 'tool_result', 'tool_use_id': 't' + mid, 'content': 'loaded', 'is_error': error}]})


class ReleaseTests(unittest.TestCase):
    """bin/release.py is what the tag-driven release workflow trusts."""

    def release(self, root, *args):
        return subprocess.run([sys.executable, str(root / 'bin/release.py'), *args], capture_output=True, text=True)

    def copy(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name) / 'repo'
        shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns('.git', '__pycache__'))
        return root

    def test_repository_is_consistent_and_has_notes(self):
        version = self.release(ROOT, 'version').stdout.strip()
        result = self.release(ROOT, 'check', '--tag', 'shnitzel-mode--v' + version)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.release(ROOT, 'notes').stdout.strip())

    def test_wrong_tag_is_refused(self):
        self.assertNotEqual(self.release(ROOT, 'check', '--tag', 'shnitzel-mode--v0.0.1').returncode, 0)

    def test_bump_moves_every_version_and_waits_for_notes(self):
        root = self.copy()
        self.assertEqual(self.release(root, 'bump', '9.8.7').returncode, 0)
        self.assertEqual(self.release(root, 'version').stdout.strip(), '9.8.7')
        result = self.release(root, 'check')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no written section for 9.8.7', result.stderr)
        self.assertNotIn(' says ', result.stderr)
        changelog = root / 'CHANGELOG.md'
        changelog.write_text(changelog.read_text().replace('Describe this release.', 'Test release.', 1))
        result = self.release(root, 'check', '--tag', 'shnitzel-mode--v9.8.7')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('shnitzel-mode--v9.8.7', (root / 'docs/cloud-sessions.md').read_text())


class AutoReleaseTests(unittest.TestCase):
    """The release workflow decides from `plan` whether a push to main ships, and as which version."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'repo'
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns('.git', '__pycache__'))
        self.git('init', '-q')
        self.commit('chore: start', add=True)
        self.version = self.release('version').strip()
        self.git('tag', 'shnitzel-mode--v' + self.version)

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=t', '-c', 'user.email=t@t', *args],
                              capture_output=True, text=True, check=True).stdout

    def commit(self, message, path=None, add=False):
        if path:
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('a') as handle:
                handle.write('\nchanged\n')
        self.git('add', '-A')
        self.git('commit', '-q', '--allow-empty', '-m', message)

    def release(self, *args):
        result = subprocess.run([sys.executable, str(self.root / 'bin/release.py'), *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def plan(self):
        return json.loads(self.release('plan'))

    def step(self, level):
        major, minor, patch = (int(x) for x in self.version.split('.'))
        return {'major': f'{major + 1}.0.0', 'minor': f'{major}.{minor + 1}.0',
                'patch': f'{major}.{minor}.{patch + 1}'}[level]

    def test_docs_readme_tests_and_ci_do_not_release(self):
        for path in ('README.md', 'docs/publishing.md', 'tests/test_contracts.py', '.github/workflows/ci.yml'):
            self.commit('docs: ' + path, path)
        plan = self.plan()
        self.assertFalse(plan['release'], plan)

    def test_a_skill_fix_is_a_patch_release(self):
        self.commit('docs: words', 'README.md')
        self.commit('fix: skill wording', 'plugins/shnitzel-mode/skills/access-review/SKILL.md')
        plan = self.plan()
        self.assertEqual((plan['release'], plan['bump'], plan['version']), (True, True, self.step('patch')))

    def test_feat_or_an_upstream_pull_is_minor_and_a_breaking_change_is_major(self):
        self.commit('chore: engine pin', 'config/upstream-lock.json')
        self.assertEqual(self.plan()['version'], self.step('minor'))
        self.commit('feat(hooks)!: drop the old hook', 'plugins/shnitzel-mode/hooks/hooks.json')
        self.assertEqual(self.plan()['version'], self.step('major'))

    def test_auto_writes_a_consistent_release(self):
        self.commit('feat: new collector', 'schedules/new-collector.txt')
        new = self.plan()['version']
        self.release('auto', new, self.version)
        self.release('check', '--tag', 'shnitzel-mode--v' + new)
        notes = self.release('notes', new)
        self.assertIn('feat: new collector', notes)
        self.assertNotIn('Describe this release.', notes)

    def test_a_merge_that_set_the_version_is_released_as_it_is(self):
        self.release('bump', '99.0.0')
        changelog = self.root / 'CHANGELOG.md'
        changelog.write_text(changelog.read_text().replace('Describe this release.', 'Hand-written notes.', 1))
        self.commit('chore: release 99.0.0')
        plan = self.plan()
        self.assertEqual((plan['release'], plan['bump'], plan['version']), (True, False, '99.0.0'))

    def test_the_workflow_sets_a_git_identity_before_it_tags(self):
        workflow = (ROOT / '.github/workflows/release.yml').read_text()
        self.assertLess(workflow.index('git config user.name'), workflow.index('git commit'))
        self.assertLess(workflow.index('git config user.name'), workflow.index('git tag -a'))
        self.assertIn('git config user.email', workflow.split('- name: Decide')[0])

    def test_the_first_release_is_the_current_version(self):
        self.git('tag', '-d', 'shnitzel-mode--v' + self.version)
        plan = self.plan()
        self.assertEqual((plan['release'], plan['bump'], plan['version']), (True, False, self.version))


class UpstreamSyncTests(unittest.TestCase):
    """The daily upstream workflow proposes a PR only for a new port release or a new pstack version."""

    def load(self):
        spec = importlib.util.spec_from_file_location('upstream_sync', ROOT / 'bin/upstream-sync.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def fake(self, module, tag, version):
        import base64
        lock = json.loads((ROOT / 'config/upstream-lock.json').read_text())
        module.upstream.resolve = lambda: {'port': {**lock['port'], 'tag': tag}, 'original': lock['original']}
        body = base64.b64encode(json.dumps({'version': version}).encode()).decode()
        module.upstream.api = lambda repo, path: {'content': body}
        return lock

    def test_same_release_is_no_update(self):
        module = self.load()
        lock = self.fake(module, None, None)
        self.fake(module, lock['port']['tag'], lock['original_version'])
        self.assertFalse(module.status()['update'])

    def test_new_port_tag_or_pstack_version_is_an_update(self):
        module = self.load()
        lock = self.fake(module, 'v99.0.0', None)
        self.fake(module, 'v99.0.0', lock['original_version'])
        self.assertTrue(module.status()['update'])
        self.fake(module, lock['port']['tag'], '99.0.0')
        self.assertTrue(module.status()['update'])

    def test_readme_engine_line_is_rewritable(self):
        module = self.load()
        self.assertTrue(module.ENGINE_LINE.search((ROOT / 'README.md').read_text()))

    def test_api_sends_the_ci_token_when_present(self):
        source = (ROOT / 'lib/upstream.py').read_text()
        self.assertIn("os.environ.get('GITHUB_TOKEN')", source)


class UsageHookTests(unittest.TestCase):
    SECRET = 'PROMPT-SECRET-DO-NOT-STORE'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {'SHNITZEL_STATE': str(self.root / 'state')})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.transcript = self.root / 'session.jsonl'

    def run_hook(self, **payload):
        import io
        usage.hook(io.StringIO(json.dumps({'session_id': 's1', 'transcript_path': str(self.transcript), **payload})))
        return usage.load(self.root / 'state/usage')

    def test_attribution_by_skill_tier_playbook_and_turn(self):
        self.transcript.write_text(
            line(type='user', message={'role': 'user', 'content': 'please ' + self.SECRET})
            + turn('m1', 5, tools=[('Read', {'file_path': '/x/.agents/skills/shnitzel-mode/SKILL.md'})])
            + line(type='user', message={'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 'tm1', 'content': self.SECRET}]})
            + turn('m2', 1, text='Shnitzel tier: Standard')
            + turn('m2', 40, tools=[('Read', {'file_path': '/e/plugins/pstack/playbooks/bug-fix.md'})]) + tool_result('m2')
            + turn('m3', 7, tools=[('Skill', {'skill': 'pstack:poteto-mode'})]) + tool_result('m3')
            + turn('m9', 1, tools=[('Skill', {'skill': 'no-such-skill'})]) + tool_result('m9', error=True)
            + turn('m4', 3)
            + line(type='user', message={'role': 'user', 'content': 'next question'})
            + turn('m5', 2)
            + line(type='user', message={'role': 'user', 'content': '<command-name>/shnitzel-mode:hld</command-name>'})
            + turn('m6', 2, model='<synthetic>') + turn('m7', 2, model='claude-mystery-9'))
        rows = {r['event_id']: r for r in self.run_hook()}
        self.assertEqual(rows['cc:m1']['feature'], 'unattributed')  # charged before the skill it loads
        self.assertEqual((rows['cc:m2']['feature'], rows['cc:m2']['tier'], rows['cc:m2']['output_tokens']), ('shnitzel-mode', 'standard', 40))
        self.assertEqual(rows['cc:m3']['playbook'], 'bug-fix')
        self.assertEqual((rows['cc:m4']['feature'], rows['cc:m4']['tier']), ('pstack:poteto-mode', 'standard'))
        self.assertEqual((rows['cc:m5']['feature'], rows['cc:m5']['tier']), ('unattributed', None))
        self.assertEqual(rows['cc:m7']['feature'], 'shnitzel-mode:hld')
        self.assertNotIn('cc:m6', rows)
        self.assertEqual(rows['cc:m2']['input_tokens'], 110)
        self.assertEqual(rows['cc:m2']['cache_write_1h_tokens'], 100)
        stored = ''.join(p.read_text() for p in (self.root / 'state/usage').rglob('*') if p.is_file())
        self.assertNotIn(self.SECRET, stored)
        self.assertNotIn('please', stored)
        # A second Stop appends nothing; a later line is picked up with the saved turn context.
        ledger = next((self.root / 'state/usage').glob('ledger-*.jsonl'))
        size = ledger.stat().st_size
        self.run_hook()
        self.assertEqual(ledger.stat().st_size, size)
        with self.transcript.open('a') as out:
            out.write(turn('m8', 1) + '{"type": "assistant", "partial')
        rows = {r['event_id']: r for r in self.run_hook()}
        self.assertEqual(rows['cc:m8']['feature'], 'shnitzel-mode:hld')

    def test_subagent_inherits_parent_feature(self):
        self.transcript.write_text(turn('p1', 1, tools=[('Skill', {'skill': 'hld'})]) + tool_result('p1'))
        agent = self.root / 'session/subagents/agent-x.jsonl'
        agent.parent.mkdir(parents=True)
        agent.write_text(line(type='user', isSidechain=True, message={'role': 'user', 'content': 'subtask'}) + turn('a1', 9))
        rows = {r['event_id']: r for r in self.run_hook(agent_transcript_path=str(agent))}
        self.assertEqual((rows['cc:a1']['feature'], rows['cc:a1']['subagent']), ('hld', True))
        self.assertFalse(rows['cc:p1']['subagent'])
        # A background subagent's later lines are picked up by the next main Stop, still attributed.
        with agent.open('a') as out:
            out.write(turn('a2', 3))
        rows = {r['event_id']: r for r in self.run_hook()}
        self.assertEqual((rows['cc:a2']['feature'], rows['cc:a2']['subagent']), ('hld', True))

    def test_opt_out_and_failures_never_raise(self):
        self.transcript.write_text(turn('m1', 1))
        (self.root / 'state').mkdir()
        (self.root / 'state/usage.off').touch()
        self.assertEqual(self.run_hook(), [])
        (self.root / 'state/usage.off').unlink()
        import io
        usage.hook(io.StringIO('not json'))
        self.assertIn('JSONDecodeError', (self.root / 'state/usage/errors.jsonl').read_text())
        self.assertEqual(len(self.run_hook(transcript_path=str(self.root / 'missing.jsonl'))), 0)

    def test_pricing_keys_and_estimate(self):
        table = json.loads(usage.PRICING.read_text())
        for model in ['claude-opus-5-5', 'claude-opus-5-5[1m]', 'anthropic.claude-opus-5-5', 'us.anthropic.claude-opus-5-5',
                      'claude-opus-5-5@20260101', 'claude-opus-5-5-20260101']:
            self.assertEqual(usage.model_key(model), 'opus-5-5', model)
        row = {'model': 'claude-opus-5-5', 'uncached_input_tokens': 1_000_000, 'cache_read_tokens': 1_000_000,
               'cache_write_5m_tokens': 1_000_000, 'cache_write_1h_tokens': 0, 'output_tokens': 1_000_000, 'input_tokens': 3_000_000}
        self.assertAlmostEqual(usage.price(row, table), 4 + 0.2 + 5 + 20)
        self.assertIsNone(usage.price({**row, 'model': 'claude-mystery-9'}, table))
        self.assertIsNone(usage.price({**row, 'model': 'claude-opus-5', 'speed': 'fast'}, table))
        self.assertTrue(table['estimate'] and table['as_of'])

    def test_report_groups_and_marks_unpriced(self):
        self.transcript.write_text(turn('m1', 1, tools=[('Skill', {'skill': 'hld'})]) + tool_result('m1') + turn('m2', 5)
                                   + turn('m3', 5, model='claude-mystery-9'))
        self.run_hook()
        result = subprocess.run([sys.executable, str(ROOT / 'bin/shnitzel-cost'), '--json', '--days', '0', '--by', 'feature,model'],
                                capture_output=True, text=True, env={**os.environ}, check=True)
        groups = json.loads(result.stdout)['groups']
        self.assertEqual(groups['feature']['hld']['calls'], 2)
        self.assertEqual(groups['model']['claude-mystery-9']['unpriced_calls'], 1)
        # --days 0: the fixture's dates are fixed, so the default 30-day window would age them out.
        text = subprocess.run([sys.executable, str(ROOT / 'bin/shnitzel-cost'), '--days', '0'], capture_output=True, text=True,
                              env={**os.environ}, check=True).stdout
        self.assertIn('not a bill', text)
        self.assertIn('*', text)


    def test_report_names_calls_with_no_skill_by_what_they_did(self):
        prompt = lambda text, at: line(type='user', uuid=at, timestamp=f'2026-11-17T10:0{at}:00Z',
                                       message={'role': 'user', 'content': text})
        self.transcript.write_text(
            prompt('run the tests', 1) + turn('a1', 3, tools=[('Bash', {'command': 'make test'})]) + tool_result('a1')
            + turn('a2', 2) + prompt('open the ticket', 2) + turn('b1', 4, tools=[('mcp__Atlassian__getJiraIssue', {})])
            + tool_result('b1') + prompt('thanks', 3) + turn('c1', 1, model='claude-sonnet-5-6'))
        self.run_hook()
        ledger = [json.loads(x) for f in (self.root / 'state/usage').glob('ledger-*.jsonl') for x in f.read_text().splitlines()]
        self.assertEqual({r['feature'] for r in ledger}, {'unattributed'})  # the ledger itself stays as recorded
        result = subprocess.run([sys.executable, str(ROOT / 'bin/shnitzel-cost'), '--json', '--days', '0', '--by', 'feature,activity,model'],
                                capture_output=True, text=True, env={**os.environ}, check=True)
        groups = json.loads(result.stdout)['groups']
        self.assertEqual(groups['feature']['no skill: shell']['calls'], 2)  # the whole turn, its closing call included
        self.assertEqual(groups['feature']['no skill: connector Atlassian']['calls'], 1)
        self.assertEqual(groups['activity']['chat']['calls'], 1)
        self.assertEqual(groups['model']['claude-sonnet-5-6']['unpriced_calls'], 0)
        self.assertEqual(usage.activity_of({'Bash': 2, 'Edit': 1}), 'code change')
        self.assertEqual(usage.activity_of({'Read': 1, 'mcp__github__get_pr': 1}), 'connector github')

    def test_pricing_has_every_current_model_at_list_price(self):
        table = json.loads(usage.PRICING.read_text())
        one = {'uncached_input_tokens': 1_000_000, 'cache_read_tokens': 1_000_000, 'cache_write_5m_tokens': 0,
               'cache_write_1h_tokens': 0, 'output_tokens': 1_000_000, 'input_tokens': 2_000_000}
        # input + cache read + output per million, from the pricing page on 2026-12-25
        for model, expected in {'claude-sonnet-5-6': 2 + 0.1 + 10, 'claude-opus-5-6': 4 + 0.2 + 20,
                                'claude-fable-5-1': 10 + 0.25 + 50, 'claude-fable-5-2': 8 + 0.2 + 40,
                                'claude-haiku-5-5': 0.5 + 0.05 + 2.5,  # over 100k prompt tokens
                                'claude-haiku-4-5-20251001': 1 + 0.1 + 5}.items():
            self.assertAlmostEqual(usage.price({**one, 'model': model}, table), expected, msg=model)


    def test_repository_is_recorded_only_when_approved(self):
        work = self.root / 'work'
        subprocess.run(['git', 'init', '-q', str(work)], check=True)
        subprocess.run(['git', '-C', str(work), 'remote', 'add', 'origin', 'ssh://github.com/Acme/Secret-Work.git'], check=True)
        self.transcript.write_text(turn('r1', 3))
        with patch.dict(os.environ, {'SHNITZEL_REPOS': ''}):
            rows = self.run_hook(cwd=str(work))
        self.assertNotIn('repo', rows[0])  # an empty list records no name and never asks git
        self.assertIsNone(usage.approved_repo(str(work), {'amitrintzler/*'}))  # not on the list: nothing
        self.assertEqual(usage.repo_of(str(work)), 'acme/secret-work')
        (self.root / 'state/repos.allow').write_text('# mine\nacme/secret-work\n')
        self.transcript.write_text(self.transcript.read_text() + turn('r2', 4))
        rows = {r['event_id']: r for r in self.run_hook(cwd=str(work))}
        self.assertEqual(rows['cc:r2']['repo'], 'acme/secret-work')
        self.assertEqual(usage.approved_repo(str(work), {'acme/*'}), 'acme/secret-work')
        self.assertIsNone(usage.approved_repo(str(self.root), {'acme/*'}))  # no remote, nothing recorded
        result = subprocess.run([sys.executable, str(ROOT / 'bin/shnitzel-cost'), '--json', '--days', '0', '--by', 'repo'],
                                capture_output=True, text=True, env={**os.environ}, check=True)
        groups = json.loads(result.stdout)['groups']['repo']
        self.assertEqual((groups['acme/secret-work']['calls'], groups['not recorded']['calls']), (1, 1))


class UsageInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.env = patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(self.home / '.claude')})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.settings = self.home / '.claude/settings.json'

    def commands(self):
        hooks = json.loads(self.settings.read_text()).get('hooks', {})
        return {e: [h['command'] for x in hooks.get(e, []) for h in x['hooks']] for e in ('Stop', 'SubagentStop')}

    def test_claude_install_adds_hook_idempotently_and_uninstall_keeps_foreign_hooks(self):
        self.settings.parent.mkdir()
        foreign = {'type': 'command', 'command': 'notify-me'}
        self.settings.write_text(json.dumps({'model': 'x', 'hooks': {'Stop': [{'hooks': [foreign]}]}}))
        install.install(self.home, ['claude'], apply=True)
        commands = self.commands()
        self.assertEqual(commands['Stop'][0], 'notify-me')
        self.assertTrue(all(any(install.USAGE_MARK in c for c in cs) for cs in commands.values()))
        self.assertEqual(install.install(self.home, ['claude'], apply=True)['writes'], [])
        install.install(self.home, ['claude'], apply=True, uninstall=True)
        self.assertEqual(json.loads(self.settings.read_text()), {'model': 'x', 'hooks': {'Stop': [{'hooks': [foreign]}]}})

    def test_opt_out_and_unreadable_settings(self):
        install.install(self.home, ['claude'], apply=True, usage=False)
        self.assertFalse(self.settings.exists())
        self.settings.write_text('{"hooks": [] // comment')
        plan = install.install(self.home, ['claude'], apply=True)
        self.assertIn('usage hook not changed', plan['warnings'][0])
        self.assertEqual(self.settings.read_text(), '{"hooks": [] // comment')

    def test_plugin_manifest_hook_runs_shipped_script(self):
        plugin = ROOT / 'plugins/shnitzel-mode'
        hooks = json.loads((plugin / '.claude-plugin/plugin.json').read_text())['hooks']
        for event in ('Stop', 'SubagentStop'):
            command = hooks[event][0]['hooks'][0]['command']
            self.assertIn('${CLAUDE_PLUGIN_ROOT}/scripts/usage.py', command)
        self.assertTrue((plugin / 'scripts/usage.py').is_file())
        self.assertTrue((plugin / 'config/model-pricing.json').is_file())


def load_trace():
    spec = importlib.util.spec_from_file_location('shnitzel_trace_test', ROOT / 'plugins/shnitzel-mode/scripts/trace.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


trace = load_trace()


class TraceTests(unittest.TestCase):
    SECRET = 'TOOL-INPUT-SECRET'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {'SHNITZEL_STATE': str(self.root / 'state'),
                                           'CLAUDE_CONFIG_DIR': str(self.root / '.claude')})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.transcript = self.root / 'session.jsonl'

    def assistant(self, mid, at, stop, tools=(), out=5):
        content = [{'type': 'tool_use', 'id': 't' + mid, 'name': n, 'input': d} for n, d in tools]
        return line(type='assistant', timestamp=at, message={'id': mid, 'model': 'claude-opus-5-5', 'stop_reason': stop,
                    'content': content, 'usage': {'input_tokens': 10, 'output_tokens': out}})

    def test_turn_trace_duration_tools_outcome_and_rating(self):
        import io
        self.transcript.write_text(
            line(type='user', uuid='u1', timestamp='2026-12-01T10:00:00Z', message={'role': 'user', 'content': 'fix it'})
            + self.assistant('m1', '2026-12-01T10:00:05Z', 'tool_use', tools=[('Bash', {'command': 'echo ' + self.SECRET})])
            + line(type='user', timestamp='2026-12-01T10:00:09Z', message={'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': 'tm1', 'content': self.SECRET, 'is_error': True}]})
            + self.assistant('m2', '2026-12-01T10:00:20Z', 'end_turn', out=50))
        usage.hook(io.StringIO(json.dumps({'session_id': 's1', 'transcript_path': str(self.transcript)})))
        stored = ''.join(p.read_text() for p in (self.root / 'state/usage').rglob('*') if p.is_file())
        self.assertNotIn(self.SECRET, stored)
        self.assertNotIn('fix it', stored)
        rows = trace.turns(0)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row['duration_s'], row['calls'], row['tool_calls'], row['tool_errors'], row['tool_ms']),
                         (20.0, 2, 1, 1, 4000))
        self.assertEqual((row['outcome'], row['tools']), ('completed', {'Bash': 1}))
        self.assertEqual(trace.main(['rate', 'good']), 0)
        summary = trace.learn(trace.turns(0), 'tier')['not stated']
        self.assertEqual((summary['turns'], summary['good'], summary['tool_error_rate']), (1, 1, 1.0))

    def test_otel_settings_add_remove_and_never_overwrite(self):
        text = json.dumps({'env': {'FOO': '1'}, 'hooks': {'SessionStart': [{'hooks': [{'type': 'command', 'command': 'mine'}]}]}})
        added = trace.otel_settings(text, True, 'python3 "/x/shnitzel-mode/scripts/trace.py" sink ensure')
        data = json.loads(added)
        self.assertEqual(data['env']['OTEL_EXPORTER_OTLP_PROTOCOL'], 'http/json')
        self.assertTrue(data['env']['OTEL_EXPORTER_OTLP_ENDPOINT'].startswith('http://127.0.0.1:'))
        self.assertFalse({'OTEL_LOG_USER_PROMPTS', 'OTEL_LOG_TOOL_DETAILS', 'OTEL_LOG_TOOL_CONTENT',
                          'OTEL_LOG_RAW_API_BODIES', 'OTEL_EXPORTER_OTLP_HEADERS'} & set(data['env']))
        self.assertEqual(len(data['hooks']['SessionStart']), 2)
        self.assertEqual(trace.otel_settings(added, True, 'python3 "/x/shnitzel-mode/scripts/trace.py" sink ensure'), added)
        self.assertEqual(json.loads(trace.otel_settings(added, False, None)), json.loads(text))
        with self.assertRaises(ValueError):
            trace.otel_settings(json.dumps({'env': {'OTEL_LOGS_EXPORTER': 'console'}}), True, None)
        self.assertNotIn('hooks', json.loads(trace.otel_settings('', True, None)))

    def test_sink_stores_json_and_report_reads_api_requests(self):
        import threading
        import urllib.request
        server = trace.ThreadingHTTPServer(('127.0.0.1', 0), trace.Sink)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        trace.otel_dir().mkdir(parents=True)
        attrs = [{'key': 'event.name', 'value': {'stringValue': 'api_request'}},
                 {'key': 'effort', 'value': {'stringValue': 'high'}},
                 {'key': 'model', 'value': {'stringValue': 'claude-opus-5-5'}},
                 {'key': 'duration_ms', 'value': {'intValue': '1200'}},
                 {'key': 'cost_usd', 'value': {'doubleValue': 0.02}}]
        body = json.dumps({'resourceLogs': [{'scopeLogs': [{'logRecords': [{'attributes': attrs}]}]}]}).encode()
        url = f'http://127.0.0.1:{server.server_address[1]}/v1/logs'
        request = urllib.request.Request(url, body, {'Content-Type': 'application/json'})
        self.assertEqual(urllib.request.urlopen(request).status, 200)
        bad = urllib.request.Request(url, b'x', {'Content-Type': 'application/x-protobuf'})
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(bad)
        records = [r for r in trace.otel_records(7) if r.get('event.name') == 'api_request']
        self.assertEqual((len(records), records[0]['effort']), (1, 'high'))

    def test_plugin_starts_sink_only_when_turned_on(self):
        hooks = json.loads((ROOT / 'plugins/shnitzel-mode/.claude-plugin/plugin.json').read_text())['hooks']
        self.assertIn('scripts/trace.py" sink ensure', hooks['SessionStart'][0]['hooks'][0]['command'])
        with patch.object(trace, 'sink_start') as start:
            trace.main(['sink', 'ensure'])
            start.assert_not_called()
            trace.marker().parent.mkdir(parents=True)
            trace.marker().touch()
            trace.main(['sink', 'ensure'])
            start.assert_called_once()


def load_central():
    spec = importlib.util.spec_from_file_location('shnitzel_central', ROOT / 'plugins/shnitzel-mode/scripts/central.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


central = load_central()


class Capture:
    """A local OTLP endpoint: records each request, answers with the status in self.status."""

    def __init__(self):
        import http.server
        import threading
        self.requests, self.status = [], 200
        capture = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
                capture.requests.append({'path': self.path, 'headers': {k.lower(): v for k, v in self.headers.items()}, 'body': json.loads(body)})
                self.send_response(capture.status)
                self.end_headers()

            def log_message(self, *_):
                pass

        self.server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def spans(self):
        return [span for request in self.requests for rs in request['body']['resourceSpans']
                for scope in rs['scopeSpans'] for span in scope['spans']]


def attrs(span):
    out = {}
    for item in span['attributes']:
        value = item['value']
        out[item['key']] = (value.get('stringValue') if 'stringValue' in value else
                            int(value['intValue']) if 'intValue' in value else
                            value.get('boolValue') if 'boolValue' in value else
                            value.get('doubleValue') if 'doubleValue' in value else
                            [v['stringValue'] for v in value['arrayValue']['values']])
    return out


class CentralTests(unittest.TestCase):
    EVENT = {'event_id': 'e1', 'session_id': 's1', 'turn_id': 'u1', 'at': '2026-12-18T10:00:00Z',
             'model': 'claude-opus-5-5', 'feature': 'bug-fix', 'tier': 'Standard', 'playbook': 'bug-fix',
             'input_tokens': 110, 'uncached_input_tokens': 10, 'cache_read_tokens': 0,
             'cache_write_5m_tokens': 0, 'cache_write_1h_tokens': 100, 'output_tokens': 40, 'subagent': False}
    SPAN = {'session_id': 's1', 'turn_id': 'u1', 'at': '2026-12-18T10:00:02Z', 'tool': 'Read',
            'duration_ms': 1500, 'ok': False, 'feature': 'bug-fix', 'tier': 'Standard'}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name) / 'state'
        clean = {k: v for k, v in os.environ.items()
                 if not k.startswith(('LANGFUSE_', 'SHNITZEL_OTLP', 'SHNITZEL_CENTRAL'))}
        clean.update({'SHNITZEL_STATE': str(self.state), 'NO_PROXY': '127.0.0.1', 'no_proxy': '127.0.0.1'})
        self.env = patch.dict(os.environ, clean, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.endpoint = Capture()
        self.addCleanup(self.endpoint.close)

    def langfuse(self):
        os.environ.update({'LANGFUSE_PUBLIC_KEY': 'pk-lf-test', 'LANGFUSE_SECRET_KEY': 'sk-lf-test',
                           'LANGFUSE_BASE_URL': self.endpoint.url})

    def outbox(self):
        path = self.state / 'central/outbox.jsonl'
        return path.read_text().splitlines() if path.is_file() else []

    def test_nothing_set_up_means_nothing_is_queued_or_sent(self):
        self.assertIsNone(central.config())
        self.assertFalse(central.enqueue([self.EVENT], [self.SPAN]))
        self.assertEqual(self.outbox(), [])
        self.assertEqual(central.flush(quiet=True), 0)
        self.assertEqual(self.endpoint.requests, [])

    def test_langfuse_gets_a_generation_and_a_tool_span_with_cost_and_no_content(self):
        self.langfuse()
        self.assertTrue(central.enqueue([self.EVENT], [self.SPAN]))
        self.assertEqual(central.flush(quiet=True), 0)
        self.assertEqual(self.outbox(), [])
        [request] = self.endpoint.requests
        self.assertEqual(request['path'], '/api/public/otel/v1/traces')
        import base64
        self.assertEqual(request['headers']['authorization'], 'Basic ' + base64.b64encode(b'pk-lf-test:sk-lf-test').decode())
        self.assertEqual(request['headers']['x-langfuse-ingestion-version'], '4')
        generation, tool = self.endpoint.spans()
        g, t = attrs(generation), attrs(tool)
        self.assertEqual(g['langfuse.observation.type'], 'generation')
        self.assertEqual(g['langfuse.observation.model.name'], 'claude-opus-5-5')
        self.assertEqual(json.loads(g['langfuse.observation.usage_details']),
                         {'input': 10, 'output': 40, 'input_cache_read': 0, 'input_cache_creation': 100})
        self.assertGreater(json.loads(g['langfuse.observation.cost_details'])['total'], 0)
        self.assertEqual(g['langfuse.session.id'], 's1')
        self.assertIn('feature:bug-fix', g['langfuse.trace.tags'])
        self.assertIn('runtime:claude_code', g['langfuse.trace.tags'])
        self.assertEqual(t['langfuse.observation.type'], 'tool')
        self.assertEqual(t['langfuse.observation.level'], 'ERROR')
        self.assertEqual(int(tool['endTimeUnixNano']) - int(tool['startTimeUnixNano']), 1_500_000_000)
        self.assertEqual(generation['traceId'], tool['traceId'])
        self.assertEqual(len(generation['traceId']), 32)
        self.assertEqual(len(generation['spanId']), 16)
        state = json.loads((self.state / 'central/state.json').read_text())
        self.assertEqual(state['sent_total'], 2)
        self.assertIsNone(state['last_error'])

    def test_span_ids_are_stable_so_a_resend_updates_instead_of_duplicating(self):
        first = central.to_spans([{'kind': 'event', 'row': self.EVENT}], None, None, 'mac', '1')
        again = central.to_spans([{'kind': 'event', 'row': self.EVENT}], None, None, 'mac', '1')
        self.assertEqual([s['spanId'] for s in first], [s['spanId'] for s in again])
        self.assertEqual([s['traceId'] for s in first], [s['traceId'] for s in again])

    def test_failed_send_keeps_the_outbox_and_a_later_send_clears_it(self):
        self.langfuse()
        central.enqueue([self.EVENT], [self.SPAN])
        self.endpoint.status = 500
        self.assertEqual(central.flush(quiet=True), 1)
        self.assertEqual(len(self.outbox()), 2)
        self.assertEqual(json.loads((self.state / 'central/state.json').read_text())['last_error'], 'HTTP 500')
        self.endpoint.status = 200
        self.assertEqual(central.flush(quiet=True), 0)
        self.assertEqual(self.outbox(), [])
        self.assertIsNone(json.loads((self.state / 'central/state.json').read_text())['last_error'])

    def test_cloud_proxy_auth_sends_no_key_of_its_own(self):
        (self.state / 'central').mkdir(parents=True)
        (self.state / 'central/proxy-auth').write_text('https://cloud.langfuse.com\n')
        cfg = central.config()
        self.assertEqual(cfg['url'], 'https://cloud.langfuse.com/api/public/otel/v1/traces')
        self.assertNotIn('Authorization', cfg['headers'])
        (self.state / 'central/proxy-auth').write_text('http://not-https.example\n')
        self.assertIsNone(central.config())

    def test_off_switch_wins_over_keys(self):
        self.langfuse()
        self.assertIsNotNone(central.config())
        os.environ['SHNITZEL_CENTRAL'] = 'off'
        self.assertIsNone(central.config())
        del os.environ['SHNITZEL_CENTRAL']
        import io
        with patch('sys.stdout', io.StringIO()):
            central.main(['off'])
            self.assertIsNone(central.config())
            central.main(['on'])
        self.assertIsNotNone(central.config())

    def test_setup_saves_keys_readable_by_the_owner_only(self):
        import io
        import stat
        with patch('sys.stdin', io.StringIO('pk-lf-abc\nsk-lf-def\n')), patch('sys.stdout', io.StringIO()):
            self.assertEqual(central.main(['setup', '--url', self.endpoint.url]), 0)
        path = self.state / 'central/langfuse.env'
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        cfg = central.config()
        self.assertEqual(cfg['source'], 'langfuse.env')
        self.assertTrue(cfg['url'].startswith(self.endpoint.url))
        with patch('sys.stdin', io.StringIO('not-a-key\n')), patch('sys.stderr', io.StringIO()):
            self.assertEqual(central.main(['setup']), 2)

    def test_usage_hook_queues_for_central_without_waiting_on_the_network(self):
        import io
        self.langfuse()
        transcript = Path(self.temp.name) / 'session.jsonl'
        transcript.write_text(line(type='user', message={'role': 'user', 'content': 'secret prompt text'})
                              + turn('m1', 5, tools=[('Read', {'file_path': '/x/secret.py'})]) + tool_result('m1'))
        with patch.object(usage, 'central_flush') as flush:
            usage.hook(io.StringIO(json.dumps({'session_id': 's1', 'transcript_path': str(transcript)})))
        flush.assert_called_once()
        queued = '\n'.join(self.outbox())
        self.assertIn('"kind":"event"', queued)
        self.assertNotIn('secret', queued)


class CentralGitTests(unittest.TestCase):
    """The git destination: a repository the user owns instead of (or beside) a cloud service."""

    def setUp(self):
        import subprocess
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote = self.root / 'data.git'
        subprocess.run(['git', 'init', '-q', '--bare', str(self.remote)], check=True)
        clean = {k: v for k, v in os.environ.items()
                 if not k.startswith(('LANGFUSE_', 'SHNITZEL_OTLP', 'SHNITZEL_CENTRAL', 'CLAUDE_CODE_REMOTE'))}
        self.env = patch.dict(os.environ, clean, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def machine(self, name, session, at='2026-12-18T10:00:00Z'):
        os.environ['SHNITZEL_STATE'] = str(self.root / name)
        os.environ['SHNITZEL_CENTRAL_GIT'] = str(self.remote)
        event = dict(CentralTests.EVENT, session_id=session, event_id=f'{session}-{at}', at=at)
        span = dict(CentralTests.SPAN, session_id=session, at=at)
        self.assertTrue(central.enqueue([event], [span]))
        return central.flush(quiet=True)

    def files(self):
        import subprocess
        out = subprocess.run(['git', '--git-dir', str(self.remote), 'ls-tree', '-r', '--name-only', 'main'],
                             capture_output=True, text=True)
        return sorted(out.stdout.split())

    def test_each_session_gets_its_own_file_and_two_machines_both_land(self):
        self.assertEqual(self.machine('mac', 's1'), 0)
        self.assertEqual(self.machine('vm', 's2'), 0)
        self.assertEqual(self.machine('mac', 's1', at='2026-12-18T11:00:00Z'), 0)
        where = central.where()
        self.assertEqual(self.files(), [f'usage/2026-12/{where}-s1.jsonl', f'usage/2026-12/{where}-s2.jsonl'])
        import subprocess
        text = subprocess.run(['git', '--git-dir', str(self.remote), 'show', f'main:usage/2026-12/{where}-s1.jsonl'],
                              capture_output=True, text=True).stdout
        self.assertEqual(len(text.splitlines()), 4)  # two turns, an event and a span each
        self.assertEqual(central._waiting('git-outbox.jsonl'), 0)

    def test_unreachable_repository_keeps_the_records_and_says_why(self):
        os.environ['SHNITZEL_STATE'] = str(self.root / 'mac')
        os.environ['SHNITZEL_CENTRAL_GIT'] = str(self.root / 'missing.git')
        central.enqueue([CentralTests.EVENT], [])
        self.assertEqual(central.flush(quiet=True), 1)
        self.assertEqual(central._waiting('git-outbox.jsonl'), 1)
        self.assertIn('cannot reach', central._state()['git_last_error'])
        os.environ['SHNITZEL_CENTRAL_GIT'] = str(self.remote)
        self.assertEqual(central.flush(quiet=True), 0)
        self.assertEqual(central._waiting('git-outbox.jsonl'), 0)
        self.assertIsNone(central._state()['git_last_error'])

    def test_cost_report_reads_every_session_in_the_repository(self):
        import io
        self.machine('mac', 's1')
        self.machine('vm', 's2')
        out = io.StringIO()
        with patch('sys.stdout', out):
            self.assertEqual(central.main(['cost', '--days', '0', '--by', 'where,session_id', '--json']), 0)
        report = json.loads(out.getvalue())
        self.assertIn('s1', json.dumps(report))
        self.assertIn('s2', json.dumps(report))

    def test_setup_git_and_off_switch(self):
        import io
        os.environ['SHNITZEL_STATE'] = str(self.root / 'mac')
        with patch('sys.stdout', io.StringIO()):
            central.main(['setup-git', str(self.remote), '--branch', 'usage'])
            self.assertEqual(central.git_config()['branch'], 'usage')
            self.assertEqual(central.git_config()['source'], 'git-remote')
            central.main(['off'])
            self.assertIsNone(central.git_config())
            self.assertFalse(central.enqueue([CentralTests.EVENT], []))
            central.main(['on'])
        self.assertIsNotNone(central.git_config())


class RetiredRoleTests(unittest.TestCase):
    def test_installer_drops_its_own_retired_role_lines_only(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            sheet = home / '.claude/pstack-models.md'
            sheet.parent.mkdir()
            sheet.write_text('bug-fix: opus\nhow explorer: inherit-parent\narchitect runners: inherit-parent, inherit-parent\n'
                             'why synthesizer: sonnet\n')
            with patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(home / '.claude')}):
                install.install(home, ['claude'], apply=True)
            text = sheet.read_text()
            self.assertNotIn('how explorer', text)
            self.assertNotIn('architect runners', text)
            self.assertIn('why synthesizer: sonnet', text)
            self.assertIn('bug-fix: opus', text)
            self.assertIn('interrogate reviewers: inherit-parent, inherit-parent', text)
            self.assertFalse(set(install.RETIRED) & set(install.ROLES + install.PANELS))


class DiagramTests(unittest.TestCase):
    """Mermaid does not render in the GitHub mobile apps, so every diagram in
    the docs is shown as a committed image with its source folded below it."""

    def test_every_mermaid_block_has_an_image_and_a_matching_source(self):
        import re
        docs = list((ROOT / 'docs').rglob('*.md')) + [ROOT / 'README.md']
        seen = 0
        for doc in docs:
            text = doc.read_text()
            for m in re.finditer(r'```mermaid\n(.*?)```', text, re.S):
                seen += 1
                before = text[:m.start()]
                img = re.findall(r'!\[[^\]]+\]\((diagrams/[\w-]+)\.png\)', before)
                self.assertTrue(img, f'{doc.name}: a Mermaid block has no image before it')
                stem = ROOT / 'docs' / img[-1]
                self.assertTrue(stem.with_suffix('.png').is_file(), f'missing {stem}.png')
                self.assertEqual(stem.with_suffix('.mmd').read_text(), m.group(1),
                                 f'{doc.name}: source differs from {stem.name}.mmd; edit both and run docs/diagrams/render.sh')
                self.assertIn('<details>', before[before.rfind(img[-1]):], f'{doc.name}: Mermaid source should be folded in <details>')
        self.assertGreater(seen, 0)


if __name__ == '__main__':
    unittest.main()
