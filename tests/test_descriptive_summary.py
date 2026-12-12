"""Descriptive reports preserve evidence without imposing improvement or confidence gates."""
import json
import shutil
import subprocess
import sys
import unittest
from helpers import Repo, harbor_job, harbor_trial


class DescriptiveSummaryTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.task = self.repo.task()

    def tearDown(self):
        self.repo.close()

    def run_data(self, name, scores, task=None, checksum='same'):
        task = task or self.task
        job = harbor_job(self.repo.relai / 'work/runs', name, len(scores))
        for index, score in enumerate(scores):
            harbor_trial(job, f't{index}', task,
                         {'looks-up-order': score} if score is not None else None,
                         checksum=checksum, exception='FixtureFailure' if score is None else None,
                         feedback={'looks-up-order': 'synthetic feedback'},
                         judges={'explains': {'score': score, 'feedback': 'synthetic feedback'}} if score is not None else None)
        return job

    def compare(self, base, cand, *args):
        out = self.repo.root / 'summary.json'
        result = self.repo.run('summarize.py', str(cand), '--baseline', str(base), '--json', str(out), *args)
        return result, json.loads(out.read_text())

    def test_constant_sparse_scores_are_observations_not_certainty(self):
        result, data = self.compare(self.run_data('before', [0.0, 0.0]), self.run_data('after', [1.0, 1.0]))
        self.assertEqual(result.returncode, 0, result.stderr)
        row = data['comparison']['rows'][0]
        self.assertEqual((row['observed_change'], row['noise']), ('higher', 0.0))
        self.assertEqual((row['baseline_scored'], row['candidate_scored']), (2, 2))
        self.assertIn('does not establish confidence', result.stdout)
        self.assertNotIn('improved', result.stdout)
        self.assertNotIn('regressed', result.stdout)

    def test_default_output_shows_each_test_with_pass_or_fail_and_named_warnings(self):
        job = self.run_data('run', [1.0, 0.5, None])
        unset = self.repo.run('summarize.py', str(job))
        self.assertIn('Pass mark: not set yet', unset.stdout)
        self.assertIn('SCORED     tests/orders  mean 0.75 (2/3 scored)', unset.stdout)
        self.assertIn('Not scored cleanly', unset.stdout, 'reasons are shown without --details')
        self.assertIn('runtime failure', unset.stdout)
        self.assertIn('warning: tests/orders is not frozen', unset.stdout, 'warnings are named, not only counted')
        self.assertEqual(unset.stdout.count('runner did not record the definitions'), 1, 'one note per run')
        self.assertNotIn('original evaluator definitions are unavailable', unset.stdout)
        self.assertIn('Judge usage: 2 call(s)', unset.stdout)
        config = self.repo.relai / 'relai.toml'
        config.write_text((config.read_text() if config.exists() else '') + '\n[scoring]\npass_mark = 0.8\n')
        self.assertIn('FAIL       tests/orders', self.repo.run('summarize.py', str(job)).stdout)
        config.write_text(config.read_text().replace('pass_mark = 0.8', 'pass_mark = 0.7'))
        self.assertIn('PASS       tests/orders', self.repo.run('summarize.py', str(job)).stdout)

    def test_judge_spend_counts_every_attempt_including_retries(self):
        job = self.run_data('run', [1.0])
        judges = next(job.glob('*/judges'))
        (judges / 'explains.attempts.jsonl').write_text(
            json.dumps({'error': 'bad verdict', 'cost_usd': 0.01}) + '\n' + json.dumps({'score': 1, 'cost_usd': 0.02}) + '\n')
        out = self.repo.root / 's.json'
        result = self.repo.run('summarize.py', str(job), '--json', str(out))
        usage = json.loads(out.read_text())['run']['judge_usage']
        self.assertEqual((usage['calls'], usage['cost_reported']), (2, 2))
        self.assertAlmostEqual(usage['cost_usd'], 0.03)
        self.assertIn('Judge usage: 2 call(s), $0.0300', result.stdout)

    def test_judge_panel_spend_counts_members_not_the_combined_result(self):
        job = self.run_data('run', [1.0])
        judges = next(job.glob('*/judges'))
        (judges / 'explains.json').write_text(json.dumps({'score': 1, 'cost_usd': 0.05, 'panel': {}}))
        (judges / 'explains.attempts.jsonl').unlink(missing_ok=True)
        for name, cost in (('a', 0.02), ('b', 0.03)):
            (judges / 'panel' / name).mkdir(parents=True)
            (judges / 'panel' / name / 'explains.json').write_text(json.dumps({'score': 1, 'cost_usd': cost}))
        out = self.repo.root / 's.json'
        self.repo.run('summarize.py', str(job), '--json', str(out))
        usage = json.loads(out.read_text())['run']['judge_usage']
        self.assertEqual((usage['calls'], usage['cost_reported']), (2, 2))
        self.assertAlmostEqual(usage['cost_usd'], 0.05)

    def test_candidate_worktree_under_relai_work_pairs_with_the_baseline(self):
        self.assertEqual(self.repo.run('freeze.py', str(self.task)).returncode, 0)
        worktree_relai = self.repo.relai / 'work/candidates/c1/relai'
        shutil.copytree(self.repo.relai / 'tests', worktree_relai / 'tests')
        shutil.copytree(self.repo.relai / 'bin', worktree_relai / 'bin')
        shutil.copy(self.repo.relai / 'README.md', worktree_relai / 'README.md')
        base = self.run_data('baseline', [0.0, 0.0])
        cand = harbor_job(worktree_relai / 'work/runs', 'c1', 2)
        for index in range(2):
            harbor_trial(cand, f't{index}', worktree_relai / 'tests/orders', {'looks-up-order': 1.0}, checksum='same',
                         feedback={'looks-up-order': 'synthetic feedback'},
                         judges={'explains': {'score': 1.0, 'feedback': 'synthetic feedback'}})
        result, data = self.compare(base, cand)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([row['test'] for row in data['comparison']['rows']], ['tests/orders'])
        self.assertNotIn('not frozen', result.stdout)
        own_copy = subprocess.run([sys.executable, str(worktree_relai / 'bin/summarize.py'), str(cand),
                                   '--baseline', str(base)], capture_output=True, text=True, cwd=self.repo.root)
        self.assertIn('higher 1', own_copy.stdout, own_copy.stdout + own_copy.stderr)

    def test_unequal_counts_keep_unavailable_spread_null(self):
        result, data = self.compare(self.run_data('before', [1.0]), self.run_data('after', [1.0, 1.0, 1.0]))
        row = data['comparison']['rows'][0]
        self.assertEqual((row['observed_change'], row['attempts'], row['noise']), ('equal', '1/3', None))
        self.assertIsNone(data['baseline']['tests']['tests/orders']['stdev'])
        self.assertEqual(data['run']['tests']['tests/orders']['stdev'], 0.0)
        self.assertIsNone(data['comparison']['overall']['se'])
        self.assertIn('equivalence', result.stdout)

    def test_unscored_evidence_is_not_comparable_or_zero(self):
        result, data = self.compare(self.run_data('before', [None]), self.run_data('after', [1.0]))
        row = data['comparison']['rows'][0]
        self.assertEqual((row['observed_change'], row['delta'], row['baseline']), ('not-comparable', None, None))
        self.assertIsNone(data['comparison']['overall'])
        self.assertIn('runtime failure 1', result.stdout)
        self.assertEqual(data['baseline']['tests']['tests/orders']['trials'][0]['status'], 'runtime failure')

    def test_details_and_concise_output_have_identical_complete_json(self):
        base, cand = self.run_data('before', [0.0, 0.5]), self.run_data('after', [0.5, 1.0])
        short, data = self.compare(base, cand)
        detailed, full = self.compare(base, cand, '--details')
        self.assertEqual(data, full)
        self.assertNotIn('| tests/orders |', short.stdout)
        self.assertIn('| tests/orders |', detailed.stdout)
        self.assertIn('Integrity warnings:', short.stdout)
        self.assertTrue(data['warnings']['candidate'])
        trials = data['run']['tests']['tests/orders']['trials']
        self.assertEqual(len(trials), 2)
        self.assertTrue(all(t['dir'] and t['evaluators'] for t in trials))

    def test_unmatched_cases_are_exposed_and_excluded_from_delta(self):
        base = self.run_data('before', [1.0])
        other = self.repo.task('another-issue')
        cand = self.run_data('after', [1.0], task=other)
        result, data = self.compare(base, cand)
        self.assertEqual(data['comparison']['rows'], [])
        self.assertEqual(data['comparison']['baseline only'], ['tests/orders'])
        self.assertEqual(data['comparison']['candidate only'], ['tests/another-issue'])
        self.assertIn('baseline only: 1 test(s)', result.stdout)

    def test_missing_resource_measurements_are_not_reported_as_zero(self):
        job = self.run_data('run', [1.0, 1.0])
        for path in job.glob('*/result.json'):
            result = json.loads(path.read_text())
            result['agent_result'] = {'n_input_tokens': 10}
            path.write_text(json.dumps(result))
        result, data = self.compare(job, job)
        self.assertIsNone(data['run']['usage']['cost_usd'])
        self.assertIsNone(data['run']['usage']['n_output_tokens'])
        self.assertEqual(data['run']['usage_counts']['n_input_tokens'], 2)
        self.assertIn('cost not measured', result.stdout)
        self.assertNotIn('$0.0000', result.stdout)

    def test_changed_runner_and_test_versions_are_advisory_and_keep_numeric_delta(self):
        base = self.run_data('before', [0.0], checksum='v1')
        cand = self.run_data('after', [1.0], checksum='v2')
        path = next(cand.glob('*/result.json'))
        path.write_text(json.dumps(json.loads(path.read_text()) | {'runner': 'native', 'runner_id': 'other'}))
        result, data = self.compare(base, cand, '--details')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(data['comparison']['rows'][0]['delta'], 1.0)
        self.assertNotIn('refused', data['comparison'])
        warnings = data['warnings']['comparison']
        self.assertTrue(any('different runners' in w for w in warnings))
        self.assertTrue(any('different test versions' in w for w in warnings))
        self.assertIn('different test versions', result.stdout)

    def test_mixed_and_missing_identity_notices_cover_run_and_baseline(self):
        base = self.run_data('before', [0.0, 1.0])
        cand = self.run_data('after', [0.5, 1.0])
        for job in (base, cand):
            paths = sorted(job.glob('*/result.json'))
            first = json.loads(paths[0].read_text()) | {'task_checksum': 'old', 'runner': 'native'}
            second = json.loads(paths[1].read_text()) | {'task_checksum': 'new', 'runner': 'native', 'runner_id': 'new'}
            paths[0].write_text(json.dumps(first))
            paths[1].write_text(json.dumps(second))
        result, data = self.compare(base, cand)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(data['comparison']['rows'][0]['delta'], 0.25)
        for side in ('candidate', 'baseline'):
            warnings = data['warnings'][side]
            self.assertTrue(any('mixed test versions' in w for w in warnings))
            self.assertTrue(any('mixed runner identities' in w for w in warnings))
            self.assertTrue(any('runner_id is missing' in w for w in warnings))
        path = next(cand.glob('*/result.json'))
        record = json.loads(path.read_text())
        record.pop('task_checksum')
        path.write_text(json.dumps(record))
        _, data = self.compare(base, cand)
        self.assertTrue(any('test version identity is missing' in w for w in data['warnings']['candidate']))

    def test_malformed_trajectory_notice_preserves_available_score(self):
        for index, text in enumerate(('invalid json', '[]')):
            with self.subTest(text=text):
                base = self.run_data(f'before{index}', [0.0])
                cand = self.run_data(f'after{index}', [1.0])
                trajectory = next(cand.glob('*/agent/trajectory.json'))
                trajectory.write_text(text)
                result, data = self.compare(base, cand)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(data['run']['tests']['tests/orders']['mean'], 1.0)
                self.assertEqual(data['comparison']['rows'][0]['delta'], 1.0)
                self.assertTrue(any('trajectory JSON' in w for w in data['warnings']['candidate']))
                self.assertEqual(trajectory.read_text(), text)

    def test_runtime_failures_are_excluded_from_evaluator_and_criteria_stats(self):
        toml = self.task / 'task.toml'
        toml.write_text(toml.read_text().replace('rubric = "tests/judge.md"\n',
                                                 'rubric = "tests/judge.md"\ncriteria = ["clarity"]\n'))
        job = harbor_job(self.repo.relai / 'work/runs', 'mixed', 3)
        harbor_trial(job, 'scored', self.task, {'looks-up-order': 1.0}, feedback={'looks-up-order': 'ok'},
                     judges={'explains': {'score': 1.0, 'feedback': 'ok',
                                          'criteria': {'clarity': {'score': 1.0, 'feedback': 'clear'}}}})
        harbor_trial(job, 'zero-token', self.task, {'looks-up-order': 0.0}, exception='AuthError',
                     feedback={'looks-up-order': 'untouched'},
                     usage={'n_input_tokens': 0, 'n_output_tokens': 0, 'cost_usd': 0.0},
                     judges={'explains': {'score': 0.0, 'feedback': 'empty',
                                          'criteria': {'clarity': {'score': 0.0, 'feedback': 'none'}}}})
        harbor_trial(job, 'crashed', self.task, None, exception='AgentSetupError')
        out = self.repo.root / 'summary.json'
        result = self.repo.run('summarize.py', str(job), '--details', '--json', str(out))
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(out.read_text())['run']
        test = data['tests']['tests/orders']
        self.assertEqual(test['status_counts']['scored'], 1)
        self.assertEqual(test['status_counts']['runtime failure'], 2)
        self.assertEqual(test['evaluators']['looks-up-order']['n'], 1)
        self.assertEqual(test['evaluators']['looks-up-order']['mean'], 1.0)
        self.assertEqual(test['evaluators']['looks-up-order']['errors'], 0)
        self.assertEqual(test['evaluators']['explains']['n'], 1)
        self.assertEqual(test['evaluators']['explains']['mean'], 1.0)
        self.assertEqual(test['evaluators']['explains']['pending'], 0)
        self.assertEqual(test['evaluators']['explains']['criteria']['clarity'], {'n': 1, 'mean': 1.0, 'none': 0})
        self.assertEqual(data['criteria']['explains']['clarity'], {'n': 1, 'mean': 1.0, 'none': 0})
