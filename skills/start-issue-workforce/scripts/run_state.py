#!/usr/bin/env python3
"""Validate and persist a workforce ledger. Records observations; never controls agents."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile

VERSION = 1
DEFAULT_MAX_CONCURRENCY = 2
SHA = re.compile(r'^[0-9a-f]{40}(?:[0-9a-f]{24})?$')
TRANSITIONS = {
    'pending': {'running', 'blocked', 'cancelled'},
    'running': {'waiting', 'verifying', 'blocked', 'cancelled', 'rework'},
    'waiting': {'running', 'verifying', 'blocked', 'cancelled', 'rework'},
    'verifying': {'accepted', 'rework', 'blocked', 'cancelled'},
    'rework': {'running', 'blocked', 'cancelled'},
    'accepted': {'integrated', 'rework', 'blocked'},
    'blocked': {'pending', 'cancelled'},
    'integrated': set(), 'cancelled': set(),
}
ISSUE_STATUSES = {'queued', 'implementing', 'reviewing', 'reworking', 'pr_ready', 'blocked', 'done', 'cancelled'}
ISSUE_ACTIVE = {'implementing', 'reviewing', 'reworking'}
MODES = {'direct', 'queue', 'deep'}
TIERS = {'easy', 'medium', 'hard'}
ROLES = {'worker', 'reviewer', 'lead'}
REVIEW_MODES = {'self', 'peer', 'deep'}
REVIEW_STATUSES = {'pending', 'running', 'clean', 'findings', 'skipped'}
ROUTING_POLICIES = {'same-family-default', 'cross-family-explicit'}
ACTIVE = {'running', 'waiting'}
TERMINAL = {'completed', 'failed', 'cancelled', 'interrupted'}
OUTCOMES = {'fixed', 'tracked', 'added', 'opened', 'dropped'}
GLOB_CHARS = set('*?[')


class StateError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise StateError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def stamp():
    return datetime.now(timezone.utc).isoformat()


def norm_checkout(path):
    return os.path.normpath(path.strip())


def norm_path(value):
    cleaned = value.strip().replace('\\', '/')
    while cleaned.startswith('./'):
        cleaned = cleaned[2:]
    return cleaned.rstrip('/') or '/'


def path_literal_prefix(pattern):
    parts = norm_path(pattern).split('/')
    prefix = []
    for part in parts:
        if any(ch in GLOB_CHARS for ch in part):
            break
        prefix.append(part)
    return '/'.join(prefix)


def paths_overlap(a_paths, b_paths):
    """Conservative overlap check for owned_paths (exact, directory prefix, or glob prefix)."""
    for raw_a in a_paths or ():
        a = norm_path(raw_a)
        a_pre = path_literal_prefix(a)
        a_glob = any(ch in GLOB_CHARS for ch in a)
        for raw_b in b_paths or ():
            b = norm_path(raw_b)
            b_pre = path_literal_prefix(b)
            b_glob = any(ch in GLOB_CHARS for ch in b)
            if a == b:
                return True
            if not a_pre or not b_pre:
                return True
            if a_pre == b_pre:
                return True
            if a_pre.startswith(b_pre + '/') or b_pre.startswith(a_pre + '/'):
                return True
            if a_glob and b.startswith(a_pre + '/'):
                return True
            if b_glob and a.startswith(b_pre + '/'):
                return True
    return False


def surfaces_overlap(a_surfaces, b_surfaces):
    a_set = {s.strip().lower() for s in (a_surfaces or ()) if text(s)}
    b_set = {s.strip().lower() for s in (b_surfaces or ()) if text(s)}
    return bool(a_set & b_set)


def dedupe_strings(values):
    seen, out = set(), []
    for item in values:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def new_state(run_id, repository, issues=(), context=None, max_concurrency=None,
              orchestrator_family=None, routing_policy=None, worker_publish=None):
    state = {'version': VERSION, 'revision': 0, 'run_id': run_id,
             'repository': repository, 'issues': dedupe_strings(list(issues)), 'owner': None,
             'context': context or {}, 'steps': {}, 'followups': {}, 'updated_at': stamp()}
    if max_concurrency is not None:
        state['max_concurrency'] = max_concurrency
    if orchestrator_family is not None:
        state['orchestrator_family'] = orchestrator_family
    if routing_policy is not None:
        state['routing_policy'] = routing_policy
    if worker_publish is not None:
        state['worker_publish'] = worker_publish
    validate(state)
    return state


def validate_string_list(values, label):
    require(isinstance(values, list) and all(text(x) for x in values), f'{label} must be a list of nonempty strings')


def validate_dag(nodes, dep_getter, label):
    visiting, done = set(), set()

    def visit(key):
        require(key not in visiting, f'{label} dependency cycle')
        if key in done:
            return
        visiting.add(key)
        for dep in dep_getter(key):
            visit(dep)
        visiting.remove(key)
        done.add(key)

    for key in nodes:
        visit(key)


def validate(state):
    require(isinstance(state, dict) and type(state.get('version')) is int and state.get('version') == VERSION,
            'unsupported or missing state version')
    try:
        json.dumps(state, allow_nan=False)
    except (TypeError, ValueError):
        raise StateError('state must contain finite JSON values') from None
    require(type(state.get('revision')) is int and state['revision'] >= 0, 'invalid revision')
    require(text(state.get('run_id')) and text(state.get('repository')), 'run/repository identity required')
    require(isinstance(state.get('issues'), list) and all(text(x) for x in state['issues']),
            'issues must be a list of qualified references')
    require(len(state['issues']) == len(set(state['issues'])), 'issues must not contain duplicates')
    require(state.get('owner') is None or text(state.get('owner')), 'invalid owner')
    require(isinstance(state.get('context'), dict), 'context must be an object')
    require(isinstance(state.get('steps'), dict), 'steps must be an object')
    require(isinstance(state.get('followups'), dict), 'followups must be an object')
    if 'max_concurrency' in state and state['max_concurrency'] is not None:
        require(type(state['max_concurrency']) is int and state['max_concurrency'] >= 1,
                'max_concurrency must be a positive integer')
    if 'orchestrator_family' in state and state['orchestrator_family'] is not None:
        require(text(state['orchestrator_family']), 'invalid orchestrator_family')
    if 'routing_policy' in state and state['routing_policy'] is not None:
        require(state['routing_policy'] in ROUTING_POLICIES, 'invalid routing_policy')
    if 'worker_publish' in state and state['worker_publish'] is not None:
        require(type(state['worker_publish']) is bool, 'worker_publish must be a boolean')

    issue_records = state.get('issue_records')
    if issue_records is not None:
        require(isinstance(issue_records, dict), 'issue_records must be an object')
        for ref, rec in issue_records.items():
            require(text(ref) and isinstance(rec, dict), 'invalid issue record')
            require(rec.get('status') in ISSUE_STATUSES, f'{ref}: invalid issue status')
            if 'mode' in rec and rec['mode'] is not None:
                require(rec['mode'] in MODES, f'{ref}: invalid issue mode')
            if 'tier' in rec and rec['tier'] is not None:
                require(rec['tier'] in TIERS, f'{ref}: invalid issue tier')
            if 'review_mode' in rec and rec['review_mode'] is not None:
                require(rec['review_mode'] in REVIEW_MODES, f'{ref}: invalid review_mode')
            if 'review_status' in rec and rec['review_status'] is not None:
                require(rec['review_status'] in REVIEW_STATUSES, f'{ref}: invalid review_status')
            if 'worker_publish' in rec and rec['worker_publish'] is not None:
                require(type(rec['worker_publish']) is bool, f'{ref}: worker_publish must be boolean')
            for sha_key in ('base', 'head'):
                if rec.get(sha_key) is not None:
                    require(sha(rec[sha_key]), f'{ref}: invalid {sha_key} SHA')
            for txt_key in ('branch', 'worktree', 'pr_url', 'pr_body_path', 'stacked_on', 'reason'):
                if rec.get(txt_key) is not None:
                    require(text(rec[txt_key]), f'{ref}: invalid {txt_key}')
            deps = rec.get('dependencies', [])
            validate_string_list(deps, f'{ref} dependencies')
            require(len(deps) == len(set(deps)) and all(d in issue_records and d != ref for d in deps),
                    f'{ref}: invalid issue dependencies')
            for list_key in ('owned_paths', 'shared_surfaces'):
                if list_key in rec and rec[list_key] is not None:
                    validate_string_list(rec[list_key], f'{ref} {list_key}')
        validate_dag(issue_records, lambda k: issue_records[k].get('dependencies', []), 'issue')

    integrations, integrated_heads, active_checkouts, active_tasks = set(), set(), set(), set()
    active_count = 0
    for key, step in state['steps'].items():
        require(text(key) and isinstance(step, dict), 'invalid step')
        require(step.get('status') in TRANSITIONS, f'{key}: invalid status')
        require(sha(step.get('base')) and text(step.get('checkout')), f'{key}: base/checkout required')
        role = step.get('role', 'worker')
        require(role in ROLES, f'{key}: invalid role')
        if 'mode' in step and step['mode'] is not None:
            require(step['mode'] in MODES, f'{key}: invalid mode')
        if 'tier' in step and step['tier'] is not None:
            require(step['tier'] in TIERS, f'{key}: invalid tier')
        if 'issue' in step and step['issue'] is not None:
            require(text(step['issue']), f'{key}: invalid issue reference')
        if 'max_attempts' in step and step['max_attempts'] is not None:
            require(type(step['max_attempts']) is int and step['max_attempts'] >= 1,
                    f'{key}: max_attempts must be a positive integer')
        for list_key in ('owned_paths', 'shared_surfaces'):
            if list_key in step and step[list_key] is not None:
                validate_string_list(step[list_key], f'{key} {list_key}')
        deps = step.get('dependencies')
        require(isinstance(deps, list) and all(text(d) for d in deps) and len(deps) == len(set(deps))
                and all(d in state['steps'] and d != key for d in deps), f'{key}: invalid dependencies')
        attempts = step.get('attempts')
        require(isinstance(attempts, list), f'{key}: attempts must be a list')
        if step.get('max_attempts') is not None:
            require(len(attempts) <= step['max_attempts'], f'{key}: attempt budget exceeded')
        ids = []
        for index, attempt in enumerate(attempts):
            require(isinstance(attempt, dict) and text(attempt.get('id')), f'{key}: invalid attempt')
            ids.append(attempt['id'])
            require(attempt.get('task_id') is None or text(attempt.get('task_id')), f'{key}: invalid task identity')
            for meta_key in ('family', 'provider', 'model', 'started_at', 'deadline_at'):
                if attempt.get(meta_key) is not None:
                    require(text(attempt[meta_key]), f'{key}: invalid attempt {meta_key}')
            if attempt.get('tier') is not None:
                require(attempt['tier'] in TIERS, f'{key}: invalid attempt tier')
            if attempt.get('options') is not None:
                require(isinstance(attempt['options'], dict), f'{key}: attempt options must be an object')
            if attempt.get('direct') is not None:
                require(type(attempt['direct']) is bool, f'{key}: attempt direct must be boolean')
            observation = attempt.get('terminal_observation')
            if observation is not None:
                require(isinstance(observation, dict) and observation.get('status') in TERMINAL
                        and text(observation.get('evidence')), f'{key}: invalid terminal observation')
            if index < len(attempts) - 1 and attempt.get('task_id'):
                require(observation is not None, f'{key}: previous runtime attempt lacks terminal evidence')
        require(len(ids) == len(set(ids)), f'{key}: duplicate attempt identity')
        if step['status'] in ACTIVE | {'verifying', 'accepted', 'integrated'}:
            require(bool(attempts), f'{key}: attempt identity required')
        if step['status'] in ACTIVE:
            active_count += 1
            require(bool(attempts) and attempts[-1].get('terminal_observation') is None,
                    f'{key}: active step must have an unfinished attempt')
            if role != 'reviewer':
                normalized = norm_checkout(step['checkout'])
                require(normalized not in active_checkouts, f'{key}: checkout has another active writer')
                active_checkouts.add(normalized)
            task_id = attempts[-1].get('task_id')
            if task_id:
                require(task_id not in active_tasks, f'{key}: runtime task already assigned to an active step')
                active_tasks.add(task_id)
        if attempts and step['status'] not in ACTIVE and attempts[-1].get('task_id'):
            require(attempts[-1].get('terminal_observation') is not None,
                    f'{key}: runtime task needs a recorded terminal observation')
        if step['status'] in {'accepted', 'integrated'}:
            accepted = step.get('accepted') or {}
            require(sha(accepted.get('head')) and isinstance(accepted.get('evidence'), list)
                    and accepted['evidence'] and all(text(x) for x in accepted['evidence']),
                    f'{key}: acceptance needs head-bound verification evidence')
        if step['status'] == 'integrated':
            integration = step.get('integration') or {}
            require(sha(integration.get('head')), f'{key}: integration head required')
            source = step['accepted']['head']
            require(source not in integrations, f'{key}: source head already integrated')
            require(integration['head'] not in integrated_heads, f'{key}: integration head already recorded')
            integrations.add(source)
            integrated_heads.add(integration['head'])
    if state.get('max_concurrency') is not None:
        require(active_count <= state['max_concurrency'],
                f'active agents ({active_count}) exceed max_concurrency ({state["max_concurrency"]})')
    validate_dag(state['steps'], lambda k: state['steps'][k]['dependencies'], 'step')
    for key, item in state['followups'].items():
        require(text(key) and isinstance(item, dict) and text(item.get('problem')),
                'followup needs stable ID and problem')
        require(item.get('outcome') == 'awaiting-answer' or item.get('outcome') in OUTCOMES,
                f'{key}: invalid followup outcome')
        require(text(item.get('evidence')), f'{key}: discovery evidence required')
        require(text(item.get('pending_question')) or item.get('outcome') != 'awaiting-answer',
                f'{key}: pending question required')
        if item.get('outcome') == 'dropped':
            require(text(item.get('authorization')), f'{key}: dropping requires recorded user decision')
        if item.get('outcome') in {'added', 'opened'}:
            require(text(item.get('authorization')) and text(item.get('tracking')),
                    f'{key}: issue mutation needs authorization and verified destination')
        if item.get('outcome') == 'tracked':
            require(text(item.get('tracking')), f'{key}: tracking evidence required')
    return state


def apply_event(state, event, owner):
    """Pure validated transition. Owner IDs coordinate writers; they are not credentials."""
    validate(state)
    require(isinstance(event, dict), 'event must be an object')
    require(text(owner), 'owner identity required')
    out = deepcopy(state)
    kind = event.get('type')
    if kind == 'claim':
        require(out['owner'] in (None, owner), f'run owned by {out["owner"]}; reconcile before claiming')
        out['owner'] = owner
    else:
        require(out['owner'] == owner, f'run owned by {out["owner"]}; claim with the current owner first')
        if kind == 'release':
            out['owner'] = None
        elif kind == 'context':
            require(isinstance(event.get('values'), dict), 'context values must be an object')
            out['context'].update(event['values'])
        elif kind == 'configure':
            for field in ('max_concurrency', 'orchestrator_family', 'routing_policy', 'worker_publish'):
                if field in event:
                    out[field] = event[field]
        elif kind == 'upsert-issue':
            ref = event.get('issue')
            values = event.get('values')
            require(text(ref) and isinstance(values, dict), 'issue reference and values object required')
            if ref not in out['issues']:
                out['issues'].append(ref)
            records = out.setdefault('issue_records', {})
            rec = records.setdefault(ref, {'status': 'queued', 'mode': 'queue', 'dependencies': []})
            rec.update(values)
        elif kind == 'add-step':
            key = event.get('step')
            require(text(key) and key not in out['steps'], 'new unique step ID required')
            step = {'status': 'pending', 'base': event.get('base'),
                    'checkout': event.get('checkout'), 'dependencies': event.get('dependencies', []),
                    'attempts': []}
            for field in ('issue', 'role', 'mode', 'tier', 'owned_paths', 'shared_surfaces', 'max_attempts'):
                if field in event and event[field] is not None:
                    step[field] = event[field]
            out['steps'][key] = step
        elif kind == 'transition':
            key, target = event.get('step'), event.get('to')
            require(key in out['steps'], 'unknown step')
            step = out['steps'][key]
            previous = step['status']
            require(target in TRANSITIONS[previous], f'invalid transition {previous} -> {target}')
            if target == 'running' and previous != 'waiting':
                require(all(out['steps'][d]['status'] in {'accepted', 'integrated'}
                            for d in step['dependencies']), 'prerequisites are not accepted')
                attempt_id = event.get('attempt_id')
                require(text(attempt_id) and all(a['id'] != attempt_id for a in step['attempts']),
                        'new attempt identity required')
                attempt = {'id': attempt_id, 'task_id': event.get('task_id'),
                           'terminal_observation': None}
                for meta_key in ('family', 'provider', 'model', 'tier', 'options', 'started_at', 'deadline_at', 'direct'):
                    if event.get(meta_key) is not None:
                        attempt[meta_key] = event[meta_key]
                step['attempts'].append(attempt)
            if previous in ACTIVE and target not in ACTIVE:
                attempt = step['attempts'][-1]
                if attempt.get('task_id'):
                    require(event.get('terminal_status') in TERMINAL and text(event.get('terminal_evidence')),
                            'record host terminal status and evidence before releasing task ownership')
                    attempt['terminal_observation'] = {'status': event['terminal_status'],
                                                        'evidence': event['terminal_evidence']}
            if target == 'accepted':
                step['accepted'] = {'head': event.get('head'), 'evidence': event.get('evidence')}
            elif target == 'integrated':
                require(event.get('source_head') == step['accepted']['head'], 'accepted source head mismatch')
                step['integration'] = {'head': event.get('head')}
            elif target in {'rework', 'pending', 'blocked'}:
                step.pop('accepted', None)
            if target in {'blocked', 'cancelled', 'rework'}:
                require(text(event.get('reason')), f'{target} needs a reason')
                step['reason'] = event['reason']
            step['status'] = target
        elif kind == 'followup':
            key, values = event.get('id'), event.get('values')
            require(text(key) and isinstance(values, dict), 'followup ID and values required')
            item = out['followups'].setdefault(key, {'outcome': 'awaiting-answer'})
            item.update(values)
        else:
            raise StateError('unknown event type')
    out['revision'] += 1
    out['updated_at'] = stamp()
    return validate(out)


@contextmanager
def writer_lock(path):
    """An exclusive local lock, with no expiry or automatic stale-lock takeover."""
    lock = path.with_name(path.name + '.lock')
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        detail = ''
        try:
            content = lock.read_text().strip()
            if content:
                detail = f' ({content})'
        except OSError:
            pass
        raise StateError(f'writer lock exists: {lock}{detail}; inspect its owner/process before recovery') from None
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(json.dumps({'pid': os.getpid(), 'created_at': stamp()}))
        yield
    finally:
        lock.unlink(missing_ok=True)


def atomic_write(path, state):
    validate(state)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(state, stream, indent=2, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load(path):
    return validate(json.loads(path.read_text()))


def mutate(path, event, owner, expected_revision=None):
    with writer_lock(path):
        state = load(path)
        require(expected_revision is None or state['revision'] == expected_revision,
                'revision changed; reload and reconcile before retrying')
        result = apply_event(state, event, owner)
        atomic_write(path, result)
        return result


def next_slots(state, max_concurrency=None):
    """Compute open agent slots and conflict-free next step/issue candidates."""
    validate(state)
    limit = max_concurrency if max_concurrency is not None else state.get('max_concurrency', DEFAULT_MAX_CONCURRENCY)
    require(type(limit) is int and limit >= 1, 'max_concurrency must be a positive integer')
    active_steps = [s for s in state['steps'].values() if s['status'] in ACTIVE]
    active_agents = len(active_steps)
    open_slots = max(0, limit - active_agents)

    occupied_checkouts = {norm_checkout(s['checkout']) for s in active_steps if s.get('role', 'worker') != 'reviewer'}
    active_paths = [p for s in active_steps for p in (s.get('owned_paths') or [])]
    active_surfaces = [surf for s in active_steps for surf in (s.get('shared_surfaces') or [])]

    step_candidates = []
    for key, step in state['steps'].items():
        if len(step_candidates) >= open_slots:
            break
        if step['status'] not in {'pending', 'rework'}:
            continue
        if not all(state['steps'][d]['status'] in {'accepted', 'integrated'} for d in step['dependencies']):
            continue
        if step.get('max_attempts') is not None and len(step['attempts']) >= step['max_attempts']:
            continue
        role = step.get('role', 'worker')
        chk = norm_checkout(step['checkout'])
        if role != 'reviewer' and chk in occupied_checkouts:
            continue
        if role != 'reviewer' and (paths_overlap(step.get('owned_paths'), active_paths)
                                   or surfaces_overlap(step.get('shared_surfaces'), active_surfaces)):
            continue
        step_candidates.append(key)
        if role != 'reviewer':
            occupied_checkouts.add(chk)
            active_paths.extend(step.get('owned_paths') or [])
            active_surfaces.extend(step.get('shared_surfaces') or [])

    issue_records = state.get('issue_records') or {}
    active_issues = [rec for rec in issue_records.values() if rec['status'] in ISSUE_ACTIVE]
    issue_open_slots = max(0, limit - max(active_agents, len(active_issues)))
    issue_paths = [p for rec in active_issues for p in (rec.get('owned_paths') or [])]
    issue_surfaces = [surf for rec in active_issues for surf in (rec.get('shared_surfaces') or [])]
    issue_candidates = []
    for ref, rec in issue_records.items():
        if len(issue_candidates) >= issue_open_slots:
            break
        if rec['status'] != 'queued':
            continue
        if not all(issue_records[d]['status'] in {'done', 'pr_ready'} for d in rec.get('dependencies', [])):
            continue
        if paths_overlap(rec.get('owned_paths'), issue_paths) or surfaces_overlap(rec.get('shared_surfaces'), issue_surfaces):
            continue
        issue_candidates.append(ref)
        issue_paths.extend(rec.get('owned_paths') or [])
        issue_surfaces.extend(rec.get('shared_surfaces') or [])

    return {
        'run_id': state['run_id'],
        'revision': state['revision'],
        'max_concurrency': limit,
        'active_agents': active_agents,
        'open_slots': open_slots,
        'step_candidates': step_candidates,
        'issue_candidates': issue_candidates,
    }


def status(state):
    validate(state)
    active = {k: {'status': s['status'], 'role': s.get('role', 'worker'), 'attempt': s['attempts'][-1]}
              for k, s in state['steps'].items() if s['status'] in ACTIVE}
    actionable = [k for k, s in state['steps'].items() if s['status'] in {'pending', 'rework'}
                  and all(state['steps'][d]['status'] in {'accepted', 'integrated'} for d in s['dependencies'])]
    slots = next_slots(state)
    out = {'run_id': state['run_id'], 'revision': state['revision'], 'owner': state['owner'],
           'active_observations_to_reconcile': active, 'actionable_after_reconciliation': actionable,
           'blocked': {k: s.get('reason') for k, s in state['steps'].items() if s['status'] == 'blocked'},
           'awaiting_verification_or_integration': {k: s['status'] for k, s in state['steps'].items()
                                                   if s['status'] in {'verifying', 'accepted'}},
           'unanswered_followups': {k: v for k, v in state['followups'].items()
                                    if v['outcome'] == 'awaiting-answer'},
           'slots': {k: slots[k] for k in ('max_concurrency', 'active_agents', 'open_slots',
                                           'step_candidates', 'issue_candidates')},
           'context': state['context']}
    if state.get('issue_records'):
        out['issues'] = {ref: {'status': rec['status'], 'mode': rec.get('mode'), 'pr_url': rec.get('pr_url')}
                         for ref, rec in state['issue_records'].items()}
    return out


def markdown_summary(summary):
    """A disposable view of canonical JSON; never a second writable ledger."""
    lines = [f'# Workforce run {summary["run_id"]}',
             f'Owner: {summary["owner"] or "unclaimed"}; revision: {summary["revision"]}.',
             '', 'Reconcile these recorded observations with current Git, host tasks, and publication before acting.']
    for key, label in [('active_observations_to_reconcile', 'Active task observations'),
                       ('actionable_after_reconciliation', 'Actionable after reconciliation'),
                       ('awaiting_verification_or_integration', 'Awaiting verification/integration'),
                       ('blocked', 'Blocked'), ('unanswered_followups', 'Unanswered follow-ups')]:
        values = summary[key]
        if values:
            lines += ['', f'## {label}']
            if isinstance(values, list):
                lines += [f'- {value}' for value in values]
            else:
                lines += [f'- {name}: {json.dumps(value, ensure_ascii=False)}' for name, value in values.items()]
    slots = summary.get('slots')
    if slots:
        lines += ['', '## Slots', f'- {json.dumps(slots, ensure_ascii=False)}']
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('init', 'apply', 'validate', 'status', 'resume', 'next-slots'))
    parser.add_argument('file', type=Path)
    parser.add_argument('--owner')
    parser.add_argument('--run-id')
    parser.add_argument('--repository')
    parser.add_argument('--issue', action='append', default=[])
    parser.add_argument('--max-concurrency', type=int)
    parser.add_argument('--family')
    parser.add_argument('--routing-policy', choices=sorted(ROUTING_POLICIES))
    parser.add_argument('--worker-publish', action='store_true', default=None)
    parser.add_argument('--event', help='JSON event path, or - for stdin')
    parser.add_argument('--expected-revision', type=int)
    parser.add_argument('--markdown', action='store_true', help='render a disposable status/resume summary')
    args = parser.parse_args(argv)
    try:
        require(not args.markdown or args.command in {'status', 'resume'}, '--markdown requires status or resume')
        if args.command == 'init':
            state = new_state(
                args.run_id, args.repository, args.issue,
                max_concurrency=args.max_concurrency,
                orchestrator_family=args.family,
                routing_policy=args.routing_policy,
                worker_publish=args.worker_publish,
            )
            args.file.parent.mkdir(parents=True, exist_ok=True)
            with writer_lock(args.file):
                require(not args.file.exists(), 'state already exists; inspect/resume it instead')
                atomic_write(args.file, state)
        elif args.command == 'apply':
            require(args.event is not None, '--event is required')
            if args.event == '-':
                import sys
                event = json.load(sys.stdin)
            else:
                event = json.loads(Path(args.event).read_text())
            state = mutate(args.file, event, args.owner, args.expected_revision)
        else:
            state = load(args.file)
        if args.command in {'status', 'resume'}:
            summary = status(state)
            print(markdown_summary(summary) if args.markdown else json.dumps(summary, indent=2, allow_nan=False))
        elif args.command == 'next-slots':
            print(json.dumps(next_slots(state, args.max_concurrency), indent=2, allow_nan=False))
        else:
            print(json.dumps(state, indent=2, allow_nan=False))
        return 0
    except (StateError, OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f'error: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
