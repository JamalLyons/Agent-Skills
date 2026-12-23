import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('route', ROOT / 'scripts/route.py')
r = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(r)


MULTI_PROVIDER = ROOT / 'tests/fixtures/multi-provider-roster.json'


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.cfg = r.load_config(MULTI_PROVIDER)
        self.snap = {p: {'weekly_left': 80, 'session_left': 80} for p in
                     ('claudeAgent', 'codex', 'cursor', 'antigravity')}

    def test_default_tiers(self):
        plan, _ = r.allocate(self.cfg, self.snap, ['easy', 'medium', 'hard'])
        for x in plan:
            self.assertIn(x['model'], [m['model'] for m in self.cfg['tiers'][x['tier']]])

    def test_no_hard_downgrade(self):
        for p in ('claudeAgent', 'codex', 'cursor', 'antigravity'):
            self.snap[p]['weekly_left'] = 0
        self.assertIsNone(r.allocate(self.cfg, self.snap, ['hard'])[0][0]['model'])

    def test_reserve_after_allocation(self):
        self.snap = {p: {'weekly_left': 31 if p == 'claudeAgent' else 0, 'session_left': 80} for p in self.snap}
        plan, _ = r.allocate(self.cfg, self.snap, ['hard'] * 3)
        self.assertEqual([bool(x['model']) for x in plan], [True, True, False])

    def test_session_budget_decrements(self):
        self.snap = {p: {'weekly_left': 100 if p == 'claudeAgent' else 0, 'session_left': 26} for p in self.snap}
        plan, _ = r.allocate(self.cfg, self.snap, ['hard'] * 3)
        self.assertEqual([bool(x['model']) for x in plan], [True, True, False])

    def test_weekly_override_keeps_session_and_clears_stale_reset(self):
        with patch.object(r, 'claude_usage', return_value={'weekly_left': 60, 'session_left': 0, 'weekly_resets': 9999}), \
             patch.object(r, 'codex_usage', return_value=None):
            s = r.snapshot(self.cfg, {'claudeAgent': 80}, now=1000)
        self.assertEqual(s['claudeAgent']['session_left'], 0)
        self.assertNotIn('weekly_resets', s['claudeAgent'])
        self.assertNotEqual(r.allocate(self.cfg, s, ['hard'])[0][0].get('provider'), 'claudeAgent')

    def test_weekly_override_above_50_ranks_with_unknown_session(self):
        snap = {p: {'weekly_left': None, 'session_left': None} for p in self.snap}
        snap['codex']['weekly_left'] = 90
        snap['antigravity']['weekly_left'] = 60
        snap['claudeAgent']['weekly_left'] = 0
        snap['cursor']['weekly_left'] = 0
        chosen = r.allocate(self.cfg, snap, ['easy'])[0][0]
        self.assertEqual(chosen['provider'], 'codex')

    def test_expired_reset_unknown(self):
        self.assertIsNone(r.observation(90, 900, 990, 1000))

    def test_stale_unknown(self):
        self.assertIsNone(r.observation(1, 9000, 100, 5000))

    def test_future_observation_unknown(self):
        self.assertIsNone(r.observation(1, 9000, 1100, 1000))

    def test_exclusion_absolute(self):
        plan, _ = r.allocate(self.cfg, self.snap, ['hard'] * 20,
                             exclude={'claudeAgent', 'cursor', 'codex', 'antigravity'})
        self.assertTrue(all(x['model'] is None for x in plan))

    def test_soft_avoid_last_resort(self):
        self.snap['claudeAgent']['weekly_left'] = 100
        self.snap['codex']['weekly_left'] = 23
        self.snap['cursor']['weekly_left'] = 0
        self.snap['antigravity']['weekly_left'] = 0
        first = r.allocate(self.cfg, self.snap, ['hard'], avoid={'claudeAgent'})[0][0]
        self.assertEqual(first['provider'], 'codex')
        self.snap['codex']['weekly_left'] = 0
        self.assertEqual(r.allocate(self.cfg, self.snap, ['hard'], avoid={'claudeAgent'})[0][0]['provider'],
                         'claudeAgent')

    def test_allowlist(self):
        plan, _ = r.allocate(self.cfg, self.snap, ['easy', 'hard'], allowed={'codex/gpt-6-luna'})
        self.assertEqual(plan[0]['model'], 'gpt-6-luna')
        self.assertIsNone(plan[1]['model'])

    def test_shared_quota(self):
        self.snap = {p: {'weekly_left': 26 if p == 'cursor' else 0, 'session_left': 80} for p in self.snap}
        plan, _ = r.allocate(self.cfg, self.snap, ['easy', 'hard', 'easy'])
        self.assertEqual([bool(x['model']) for x in plan], [True, True, False])

    def test_same_family_default_tiers_deterministically(self):
        plan, _ = r.allocate(self.cfg, self.snap, ['easy', 'medium', 'hard'], orchestrator_family='claude')
        self.assertEqual([x['model'] for x in plan], ['claude-haiku-4-5', 'claude-sonnet-4-6', 'claude-opus-5-5'])
        self.assertTrue(all(x['family'] == 'claude' for x in plan))

        gplan, _ = r.allocate(self.cfg, self.snap, ['easy', 'medium', 'hard'],
                              orchestrator_family='antigravity/gemini-4-neon')
        self.assertEqual([x['provider'] for x in gplan], ['antigravity', 'antigravity', 'antigravity'])
        self.assertEqual([x['options']['thought_level'] for x in gplan], ['high', 'medium', 'high'])

    def test_same_family_stops_without_fallback_and_uses_ordered_fallback_when_configured(self):
        self.snap['claudeAgent']['weekly_left'] = 5
        blocked, _ = r.allocate(self.cfg, self.snap, ['medium'], orchestrator_family='claude')
        self.assertIsNone(blocked[0]['model'])
        self.assertIn('fallback_families', blocked[0]['reason'])

        fb, _ = r.allocate(self.cfg, self.snap, ['medium'], orchestrator_family='claude',
                           fallback_families=['openai', 'gemini'])
        self.assertEqual(fb[0]['family'], 'openai')
        self.assertTrue(fb[0]['fallback_used'])

        self.snap['codex']['weekly_left'] = 5
        fb2, _ = r.allocate(self.cfg, self.snap, ['medium'], orchestrator_family='claude',
                            fallback_families=['openai', 'gemini'])
        self.assertEqual(fb2[0]['family'], 'gemini')
        self.assertTrue(fb2[0]['fallback_used'])

    def test_same_family_synthesizes_real_host_allow_models(self):
        synthesized = r.synthesize_allowed_entries(self.cfg, ['antigravity/gemini-2.5-flash', 'antigravity/gemini-2.5-pro'])
        plan, _ = r.allocate(synthesized, self.snap, ['easy', 'medium', 'hard'],
                             allowed={'antigravity/gemini-2.5-flash', 'antigravity/gemini-2.5-pro'},
                             orchestrator_family='gemini')
        self.assertEqual([x['model'] for x in plan], ['gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.5-pro'])
        self.assertEqual([x['options']['thought_level'] for x in plan], ['low', 'medium', 'high'])

    def test_single_model_family_tiers_via_effort_knobs(self):
        synthesized = r.synthesize_allowed_entries(self.cfg, ['cursor/grok-4.7'])
        plan, _ = r.allocate(synthesized, self.snap, ['easy', 'medium', 'hard'],
                             allowed={'cursor/grok-4.7'}, orchestrator_family='grok')
        self.assertEqual([x['model'] for x in plan], ['grok-4.7', 'grok-4.7', 'grok-4.7'])
        self.assertEqual([x['options']['reasoning_effort'] for x in plan], ['low', 'medium', 'medium'])

    def test_bad_percent_and_boolean_config_values(self):
        for x in ('nan', 'inf', -1, 101, True):
            with self.subTest(x=x), self.assertRaises(ValueError):
                r.percent(x)
        with tempfile.TemporaryDirectory() as d:
            bad = copy.deepcopy(self.cfg)
            bad['routing']['preferred_bonus'] = True
            p = Path(d) / 'bad.json'
            p.write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError, 'numeric'):
                r.load_config(p)

    def test_unknown_tier(self):
        with self.assertRaisesRegex(ValueError, 'steps must contain only'):
            r.allocate(self.cfg, self.snap, ['mega'])

    def test_codex_uses_event_not_mtime_and_ignores_newer_empty_window(self):
        with tempfile.TemporaryDirectory() as d, patch.object(Path, 'home', return_value=Path(d)):
            folder = Path(d) / '.codex/sessions'
            folder.mkdir(parents=True)

            def event(ts, used, win=300):
                return {'timestamp': ts, 'type': 'event_msg', 'payload': {
                    'type': 'token_count',
                    'rate_limits': {'primary': {'window_minutes': win, 'used_percent': used, 'resets_at': 6000}}
                }}

            (folder / 'a.jsonl').write_text(json.dumps(event(4500, 30)) + '\n' + json.dumps(event(4800, 5, win=60)) + '\n')
            (folder / 'b.jsonl').write_text(json.dumps(event(4000, 90)) + '\n')
            os.utime(folder / 'b.jsonl', (6000, 6000))
            self.assertEqual(r.codex_usage(5000)['session_left'], 70)

    def test_unknown_window_not_mislabeled(self):
        with tempfile.TemporaryDirectory() as d, patch.object(Path, 'home', return_value=Path(d)):
            f = Path(d) / '.codex/sessions'
            f.mkdir(parents=True)
            (f / 'a.jsonl').write_text(json.dumps({'timestamp': 4500, 'type': 'event_msg', 'payload': {
                'type': 'token_count',
                'rate_limits': {'primary': {'window_minutes': 60, 'used_percent': 5}}
            }}) + '\n')
            self.assertIsNone(r.codex_usage(5000)['session_left'])

    def test_cli_invalid_input_clean_error(self):
        for args in (['--steps', 'easy,,hard'], ['--set', 'gpt=nan'], ['--exclude', 'made-up'],
                     ['--steps', 'unknown'], ['--family', 'unknown-fam'],
                     ['--family', 'claude', '--orchestrator-model', 'claudeAgent/claude-opus-5-5']):
            with self.subTest(args=args), patch('sys.argv', ['route.py'] + args), \
                 patch.object(r, 'snapshot', return_value=self.snap), \
                 contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as ex:
                    r.main()
                self.assertEqual(ex.exception.code, 2)
                self.assertNotIn('Traceback', err.getvalue())

    def test_malformed_cache_unknown(self):
        with tempfile.TemporaryDirectory() as d, patch.object(Path, 'home', return_value=Path(d)):
            (Path(d) / '.claude.json').write_text('{broken')
            self.assertIsNone(r.claude_usage(5000))


class BundledRosterTests(unittest.TestCase):
    """The shipped config.json: Claude in every tier, Grok only for easy steps."""

    def setUp(self):
        self.cfg = r.load_config()
        self.snap = {p: {'weekly_left': 80, 'session_left': 80} for p in ('claudeAgent', 'cursor')}

    def route(self, *steps, **kw):
        cfg = r.synthesize_allowed_entries(self.cfg, kw['allowed']) if 'allowed' in kw else self.cfg
        return [x.get('model') for x in r.allocate(cfg, self.snap, list(steps), **kw)[0]]

    def test_claude_orchestrator_stays_on_claude(self):
        self.assertEqual(self.route('easy', 'medium', 'hard', orchestrator_family='claude'),
                         ['claude-haiku-5-5', 'claude-sonnet-5-6', 'claude-opus-5-6'])

    def test_grok_fallback_takes_easy_steps_only(self):
        self.snap['claudeAgent']['weekly_left'] = 5
        self.assertEqual(self.route('easy', 'medium', 'hard', orchestrator_family='claude', fallback_families=['grok']),
                         ['grok-4.7', None, None])

    def test_grok_never_gets_medium_or_hard_even_when_allowed_or_leading(self):
        self.assertEqual(self.route('easy', 'medium', 'hard', orchestrator_family='claude', allowed={'cursor/grok-4.7'}),
                         ['grok-4.7', None, None])
        self.assertEqual(self.route('easy', 'medium', 'hard', orchestrator_family='grok'), ['grok-4.7', None, None])
        self.assertEqual(self.route('easy', 'medium', 'hard', allowed={'cursor/grok-5', 'cursor/composer-2.5'}, avoid=()).count(None), 2)

    def test_grok_runs_at_high_effort(self):
        for allowed in ({'cursor/grok-4.7'}, {'cursor/grok-5'}):  # listed, and matched by tier rule
            cfg = r.synthesize_allowed_entries(self.cfg, allowed)
            step = r.allocate(cfg, self.snap, ['easy'], allowed=allowed)[0][0]
            self.assertEqual(step['options'], {'reasoning_effort': 'high'})

    def test_sparing_claude_moves_only_easy_steps(self):
        self.assertEqual(self.route('easy', 'medium', 'hard', avoid={'claudeAgent'}),
                         ['grok-4.7', 'claude-sonnet-5-6', 'claude-opus-5-6'])


class DetectionTests(unittest.TestCase):
    def detect(self, files, no_tools=False):
        with tempfile.TemporaryDirectory() as d:
            for name, content in files.items():
                (Path(d) / name).write_text(content)
            env = dict(os.environ)
            if no_tools:
                bindir = Path(d) / 'bin'
                bindir.mkdir()
                for cmd in ('grep', 'tr', 'ls'):
                    import shutil
                    (bindir / cmd).symlink_to(shutil.which(cmd))
                env['PATH'] = str(bindir)
            return subprocess.run(['/bin/bash', str(ROOT / 'scripts/detect_checks.sh')], cwd=d, env=env,
                                  text=True, capture_output=True, check=True).stdout

    def test_just_without_installed_just_does_not_duplicate(self):
        out = self.detect({'justfile': 'test:\n    echo ok\n'}, no_tools=True)
        self.assertEqual(out.count('just test'), 1)

    def test_pyproject_ruff_requires_tool_section(self):
        out_false = self.detect({'pyproject.toml': '[project]\ndescription = "no truffle here"\n'})
        self.assertNotIn('ruff check', out_false)
        out_true = self.detect({'pyproject.toml': '[tool.ruff.lint]\nselect = ["E"]\n'})
        self.assertIn('ruff check .', out_true)

    def test_no_candidates_message(self):
        self.assertIn('No candidate checks', self.detect({'Makefile': 'deploy:\n\techo nope\n'}))

    def test_malformed_package_message(self):
        self.assertIn('No candidate checks', self.detect({'package.json': '{broken'}))

    def test_cargo_check_hints(self):
        self.assertIn('cargo fmt --check', self.detect({'Cargo.toml': ''}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
