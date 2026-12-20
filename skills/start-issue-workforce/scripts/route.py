#!/usr/bin/env python3
"""Advisory routing from bounded local cache reads; never dispatches or contacts providers."""
import argparse
import glob
import json
import math
import os
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_AGE = 3600
MAX_BYTES = 1024 * 1024
VALID_TIERS = ('easy', 'medium', 'hard')
ALIASES = {'gemini': 'antigravity', 'gpt': 'codex', 'openai': 'codex',
           'claude': 'claudeAgent', 'anthropic': 'claudeAgent',
           'grok': 'cursor', 'composer': 'cursor', 'xai': 'cursor'}


def percent(v):
    if isinstance(v, bool):
        raise ValueError('percent must be numeric')
    v = float(v)
    if not math.isfinite(v) or not 0 <= v <= 100:
        raise ValueError('percent must be finite and between 0 and 100')
    return v


def positive_number(v, label):
    if isinstance(v, bool):
        raise ValueError(f'{label} must be numeric')
    n = float(v)
    if not math.isfinite(n) or n <= 0:
        raise ValueError(f'{label} must be finite and positive')
    return n


def timestamp(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        n = float(v)
    else:
        n = datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()
    if not math.isfinite(n):
        raise ValueError('invalid timestamp')
    return n


def load_config(path=None):
    cfg = json.loads(Path(path or HERE.parent / 'config.json').read_text())
    if not isinstance(cfg, dict) or not isinstance(cfg.get('tiers'), dict):
        raise ValueError('config needs a tiers object')
    tier_keys = set(cfg['tiers'])
    if not {'easy', 'hard'}.issubset(tier_keys) or tier_keys - set(VALID_TIERS):
        raise ValueError('tiers must include easy and hard (and optionally medium)')
    for models in cfg['tiers'].values():
        if not isinstance(models, list):
            raise ValueError('each tier must be a model list')
        for m in models:
            if not isinstance(m, dict) or not isinstance(m.get('provider'), str) or not m['provider'].strip() or not isinstance(m.get('model'), str) or not m['model'].strip():
                raise ValueError('invalid model identity')
            if not isinstance(m.get('options'), dict):
                raise ValueError('model options must be an object')
            if 'family' in m and (not isinstance(m['family'], str) or not m['family'].strip()):
                raise ValueError('model family must be a nonempty string')
    families = cfg.get('families')
    if families is not None:
        if not isinstance(families, dict):
            raise ValueError('families must be an object')
        for fname, spec in families.items():
            if not isinstance(fname, str) or not fname.strip() or not isinstance(spec, dict):
                raise ValueError('invalid family specification')
            for list_key in ('providers', 'model_patterns'):
                vals = spec.get(list_key, [])
                if not isinstance(vals, list) or not all(isinstance(x, str) and x.strip() for x in vals):
                    raise ValueError(f'family {fname} {list_key} must be a list of nonempty strings')
            rules = spec.get('tier_rules', {})
            if not isinstance(rules, dict) or set(rules) - set(VALID_TIERS):
                raise ValueError(f'family {fname} tier_rules must use easy, medium, or hard')
            for rlist in rules.values():
                if not isinstance(rlist, list):
                    raise ValueError(f'family {fname} tier rule must be a list')
                for rule in rlist:
                    if not isinstance(rule, dict) or not isinstance(rule.get('match'), str) or not rule['match'].strip():
                        raise ValueError(f'family {fname} tier rule needs match string')
                    if not isinstance(rule.get('options', {}), dict):
                        raise ValueError(f'family {fname} tier rule options must be an object')
    r = cfg['routing']
    for k in ('min_weekly_left_pct', 'min_session_left_pct', 'assumed_left_pct_when_unknown'):
        percent(r[k])
    for tier in tier_keys:
        if tier not in r.get('step_cost_pct', {}):
            raise ValueError(f'step_cost_pct missing tier {tier}')
        if percent(r['step_cost_pct'][tier]) <= 0:
            raise ValueError('step cost must be positive')
    for k in ('preferred_bonus', 'reset_soon_hours', 'reset_soon_bonus'):
        positive_number(r[k], k)
    return cfg


def load_profile(path):
    """Read explicit local preferences. A profile is neither approval nor availability."""
    if path is None:
        return {}
    profile = json.loads(Path(path).read_text())
    if not isinstance(profile, dict) or type(profile.get('version')) is not int or profile['version'] != 1:
        raise ValueError('profile version must be 1')
    known = {'version', 'config', 'allow_models', 'exclude', 'avoid', 'fallback_families', 'workflow_preferences'}
    if set(profile) - known:
        raise ValueError('unknown profile fields: ' + ', '.join(sorted(set(profile) - known)))
    for name in ('allow_models', 'exclude', 'avoid', 'fallback_families'):
        if name in profile and (not isinstance(profile[name], list) or
                not all(isinstance(x, str) and x.strip() for x in profile[name])):
            raise ValueError(f'profile {name} must be a list of nonempty strings')
    preferences = profile.get('workflow_preferences', {})
    allowed_prefs = {'max_concurrency', 'review_budget', 'publication', 'worker_publish'}
    if not isinstance(preferences, dict) or set(preferences) - allowed_prefs:
        raise ValueError('invalid workflow_preferences fields')
    for key in ('max_concurrency', 'review_budget'):
        if key in preferences and (type(preferences[key]) is not int or preferences[key] < (1 if key == 'max_concurrency' else 0)):
            raise ValueError(f'profile {key} must be a valid integer')
    if 'publication' in preferences and preferences['publication'] not in ('local-only', 'propose-pr'):
        raise ValueError('profile publication must be local-only or propose-pr; neither grants permission')
    if 'worker_publish' in preferences and type(preferences['worker_publish']) is not bool:
        raise ValueError('profile worker_publish must be a boolean; it is a preference, not authorization')
    if 'config' in profile:
        if not isinstance(profile['config'], str) or not profile['config'].strip():
            raise ValueError('profile config must name a config file')
        candidate = Path(profile['config']).expanduser()
        profile['config'] = str(candidate if candidate.is_absolute() else Path(path).resolve().parent / candidate)
    return profile


def configured_providers(cfg):
    providers = {m['provider'] for models in cfg['tiers'].values() for m in models}
    for spec in (cfg.get('families') or {}).values():
        providers.update(spec.get('providers', []))
    return providers


def model_family(cfg, provider, model='', explicit_family=None):
    if explicit_family:
        return explicit_family.strip().lower()
    families = cfg.get('families') or {}
    model_l = model.lower()
    provider_l = provider.lower()
    for fname, spec in families.items():
        if any(pat.lower() in model_l for pat in spec.get('model_patterns', [])) and model_l:
            return fname.lower()
    for fname, spec in families.items():
        if any(p.lower() == provider_l for p in spec.get('providers', [])):
            return fname.lower()
    return provider_l


def resolve_family(cfg, raw):
    """Resolve a family name, provider ID, or provider/model string to a canonical family."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('family or model identity must be nonempty')
    token = raw.strip()
    if '/' in token:
        provider, model = token.split('/', 1)
        return model_family(cfg, provider.strip(), model.strip())
    families = cfg.get('families') or {}
    low = token.lower()
    for fname in families:
        if fname.lower() == low:
            return fname.lower()
    for fname, spec in families.items():
        if any(p.lower() == low for p in spec.get('providers', [])):
            return fname.lower()
        if any(pat.lower() in low for pat in spec.get('model_patterns', [])):
            return fname.lower()
    if low in ALIASES:
        return model_family(cfg, ALIASES[low], low)
    return low


def known_families(cfg):
    fams = {f.lower() for f in (cfg.get('families') or {})}
    for models in cfg['tiers'].values():
        for m in models:
            fams.add(model_family(cfg, m['provider'], m['model'], m.get('family')))
    return fams


def synthesize_allowed_entries(cfg, allowed):
    """Add capability-validated provider/model entries for known families not statically listed."""
    roster = {m['provider'] + '/' + m['model'] for models in cfg['tiers'].values() for m in models}
    families = cfg.get('families') or {}
    family_providers = {p for spec in families.values() for p in spec.get('providers', [])}
    missing = set(allowed) - roster
    if not missing:
        return cfg
    unknown = []
    out = json.loads(json.dumps(cfg))
    for entry in sorted(missing):
        if '/' not in entry:
            unknown.append(entry)
            continue
        provider, model = entry.split('/', 1)
        if not provider.strip() or not model.strip() or provider not in family_providers:
            unknown.append(entry)
            continue
        fam = model_family(out, provider, model)
        spec = (out.get('families') or {}).get(fam, {})
        tier_rules = spec.get('tier_rules') or {}
        matched_any = False
        model_l = model.lower()
        for tier in out['tiers']:
            for rule in tier_rules.get(tier, []):
                if rule['match'].lower() in model_l:
                    out['tiers'][tier].append({
                        'model': model,
                        'provider': provider,
                        'family': fam,
                        'options': dict(rule.get('options') or {}),
                    })
                    matched_any = True
                    break
        if not matched_any:
            for tier in out['tiers']:
                out['tiers'][tier].append({
                    'model': model,
                    'provider': provider,
                    'family': fam,
                    'options': {},
                })
    if unknown:
        raise ValueError('allow-model is not in configured roster: ' + ', '.join(unknown))
    return out


def observation(used, reset, observed, now):
    # Past resets cannot establish usage in the new window.
    if observed is None or not 0 <= now - observed <= MAX_AGE:
        return None
    if reset is not None and timestamp(reset) <= now:
        return None
    return 100 - percent(used) if used is not None else None


def claude_usage(now):
    try:
        p = Path.home() / '.claude.json'
        if p.stat().st_size > MAX_BYTES:
            return None
        d = json.loads(p.read_text()).get('cachedUsageUtilization') or {}
        observed = timestamp(d['fetchedAtMs'] / 1000)
        out = {'source': 'local Claude cache', 'age_min': round((now - observed) / 60)}
        for key, window in [('session', 'five_hour'), ('weekly', 'seven_day')]:
            w = (d.get('utilization') or {}).get(window) or {}
            out[key + '_left'] = observation(w.get('utilization'), w.get('resets_at'), observed, now)
            if out[key + '_left'] is not None and w.get('resets_at'):
                out[key + '_resets'] = timestamp(w['resets_at'])
        return out
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def codex_usage(now):
    candidates = []
    # Bounded tail read per file; glob still enumerates matching paths.
    files = glob.glob(str(Path.home() / '.codex/sessions/**/*.jsonl'), recursive=True)

    def mtime(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return 0

    for p in sorted(files, key=mtime, reverse=True)[:25]:
        try:
            with open(p, 'rb') as f:
                f.seek(0, 2)
                start = max(0, f.tell() - MAX_BYTES)
                f.seek(start)
                if start:
                    f.readline()  # discard partial first line
                lines = f.read(MAX_BYTES).decode('utf-8', errors='replace').splitlines()
            for line in lines:
                try:
                    event = json.loads(line)
                    payload = event.get('payload') or {}
                    if event.get('type') != 'event_msg' or payload.get('type') != 'token_count':
                        continue
                    rl = payload.get('rate_limits')
                    if not isinstance(rl, dict):
                        continue
                    observed = timestamp(event['timestamp'])
                    out = {'source': 'local Codex event', 'age_min': round((now - observed) / 60),
                           'weekly_left': None, 'session_left': None}
                    for w in (rl.get('primary'), rl.get('secondary')):
                        if not isinstance(w, dict):
                            continue
                        key = {300: 'session', 10080: 'weekly'}.get(w.get('window_minutes'))
                        if key:
                            out[key + '_left'] = observation(w.get('used_percent'), w.get('resets_at'), observed, now)
                            if out[key + '_left'] is not None and w.get('resets_at'):
                                out[key + '_resets'] = timestamp(w['resets_at'])
                    if observed <= now:
                        has_obs = out['weekly_left'] is not None or out['session_left'] is not None
                        candidates.append((has_obs, observed, out))
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                    continue
        except OSError:
            continue
    return max(candidates, key=lambda x: (x[0], x[1]))[2] if candidates else None


def snapshot(cfg, sets, now=None, read_caches=True):
    now = time.time() if now is None else now
    providers = {m['provider'] for models in cfg['tiers'].values() for m in models}
    alias = lambda s: s if s in providers else ALIASES.get(s.lower(), s)
    raw_overrides = dict(cfg.get('usage_overrides') or {})
    overrides = {alias(k): v for k, v in raw_overrides.items()}
    overrides.update({alias(k): v for k, v in sets.items()})
    unknown = set(overrides) - providers
    if unknown:
        raise ValueError('unknown override provider: ' + ', '.join(sorted(unknown)))
    live = {}
    if read_caches:
        for provider, reader in (('claudeAgent', claude_usage), ('codex', codex_usage)):
            if provider in providers:
                live[provider] = reader(now)
    out = {}
    for p in sorted(providers):
        s = dict(live.get(p) or {'weekly_left': None, 'session_left': None, 'source': 'unknown'})
        if p in overrides:
            v = overrides[p]
            s['weekly_left'] = percent(v['weekly_left_pct'] if isinstance(v, dict) else v)
            s['weekly_source'] = 'user-provided weekly override (no freshness guarantee)'
            s.pop('weekly_resets', None)
        out[p] = s
    return out


def allocate(cfg, snap, steps, avoid=(), exclude=(), allowed=None,
             orchestrator_family=None, fallback_families=(), allow_cross_family=False, now=None):
    valid = set(cfg['tiers'])
    if any(t not in valid for t in steps):
        expected = ' or '.join(sorted(valid))
        raise ValueError(f'steps must contain only {expected}')
    now = time.time() if now is None else now
    r = cfg['routing']
    primary_family = resolve_family(cfg, orchestrator_family) if orchestrator_family else None
    fallbacks = [resolve_family(cfg, f) for f in fallback_families]
    fallbacks = [f for f in fallbacks if f != primary_family]
    fallback_rank = {fam: idx for idx, fam in enumerate(fallbacks)}
    explicit_allowed_families = set()
    if allowed is not None:
        for entry in allowed:
            if '/' in entry:
                prov, mod = entry.split('/', 1)
                explicit_allowed_families.add(model_family(cfg, prov, mod))

    remaining, notes = {}, {}
    for p, s in snap.items():
        remaining[p] = {w: percent(s[w + '_left']) if s.get(w + '_left') is not None
                        else percent(r['assumed_left_pct_when_unknown']) for w in ('weekly', 'session')}
        notes[p] = []
        if any(s.get(w + '_left') is None for w in ('weekly', 'session')):
            notes[p].append('unknown window(s): configured assumption used; not observed quota')
        if p in exclude:
            notes[p].append('excluded')
        elif p in avoid:
            notes[p].append('spared unless no eligible alternative')

    plan = []
    for i, tier in enumerate(steps, 1):
        cost = percent(r['step_cost_pct'][tier])
        candidates = []
        for idx, m in enumerate(cfg['tiers'][tier]):
            p = m['provider']
            fam = model_family(cfg, p, m['model'], m.get('family'))
            model_key = p + '/' + m['model']
            if p in exclude or (allowed is not None and model_key not in allowed):
                continue
            family_priority = 0
            if primary_family is not None:
                if fam == primary_family:
                    family_priority = 3
                elif fam in fallback_rank:
                    family_priority = 2
                elif allow_cross_family:
                    family_priority = 1
                elif allowed is not None and fam in explicit_allowed_families:
                    family_priority = 1
                else:
                    continue
            headroom = remaining[p]
            if any(headroom[w] - cost < r['min_' + w + '_left_pct'] for w in ('weekly', 'session')):
                continue
            known = [headroom[w] for w in ('weekly', 'session') if snap[p].get(w + '_left') is not None]
            score_base = min(known) if known else min(headroom.values())
            score = score_base * (r['preferred_bonus'] if m.get('preferred') else 1)
            # Reset bonuses only apply to trustworthy future reset metadata if supplied.
            reset = snap[p].get('weekly_resets')
            if reset and 0 < timestamp(reset) - now < r['reset_soon_hours'] * 3600:
                score *= r['reset_soon_bonus']
            fb_order = -fallback_rank[fam] if fam in fallback_rank else 0
            # Deterministic priority: family tier > fallback order > not avoided > score > declared ladder order
            candidates.append((family_priority, fb_order, p not in avoid, score, -idx, fam, m))
        if not candidates:
            if primary_family is not None and not fallbacks and not allow_cross_family:
                reason = (f'no eligible model in family {primary_family} for tier {tier} with estimated reserve; '
                          'pass --allow-cross-family or configure fallback_families to spill over')
            else:
                reason = 'no eligible model in tier with estimated reserve'
            plan.append({'step': i, 'tier': tier, 'model': None, 'reason': reason})
            continue
        candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3], x[4]), reverse=True)
        chosen_priority, _, _, _, _, fam, m = candidates[0]
        for w in ('weekly', 'session'):
            remaining[m['provider']][w] -= cost
        item = {'step': i, 'tier': tier, 'model': m['model'], 'provider': m['provider'],
                'family': fam, 'options': m['options']}
        if primary_family is not None and fam != primary_family:
            item['fallback_used'] = True
            item['fallback_reason'] = 'primary family unavailable or below reserve' if chosen_priority >= 1 else 'override'
        plan.append(item)
    return plan, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--steps', default='')
    ap.add_argument('--set', action='append', default=[], metavar='PROVIDER=WEEKLY_PERCENT_LEFT')
    ap.add_argument('--config', type=Path, help='custom roster/routing JSON; any host-supported provider/model IDs')
    ap.add_argument('--profile', type=Path, help='explicit local profile JSON; never grants permission')
    ap.add_argument('--ignore-profile-routing', action='store_true', help='ignore saved model/avoid/exclude/fallback constraints for this invocation')
    ap.add_argument('--read-local-usage', action='store_true', help='opt in to recognized local usage cache reads')
    ap.add_argument('--avoid', action='append', help='explicit list replaces profile avoid preferences')
    ap.add_argument('--exclude', action='append', help='explicit list replaces profile exclusions')
    ap.add_argument('--allow-model', action='append', help='repeat capability-approved provider/model')
    ap.add_argument('--family', help='orchestrator model family (default same-family routing)')
    ap.add_argument('--orchestrator-model', help='orchestrator provider/model used to infer default family')
    ap.add_argument('--fallback-family', action='append', help='ordered fallback family list; replaces profile fallback_families')
    ap.add_argument('--allow-cross-family', action='store_true', help='opt in to spillover outside the orchestrator family when reserve is exhausted')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    alias = lambda s: ALIASES.get(s.lower(), s)
    try:
        profile = load_profile(a.profile)
        cfg = load_config(a.config or profile.get('config'))
        saved = {} if a.ignore_profile_routing else profile
        allowed = a.allow_model if a.allow_model is not None else saved.get('allow_models')
        if allowed is not None:
            cfg = synthesize_allowed_entries(cfg, allowed)
        providers = {m['provider'] for models in cfg['tiers'].values() for m in models}
        sets = {}
        for arg in a.set:
            k, v = arg.split('=', 1)
            sets[k] = percent(v.rstrip('%'))
        # Exact configured IDs win over convenience aliases, including custom providers.
        provider_id = lambda p: p if p in providers else alias(p)
        sets = {provider_id(p): v for p, v in sets.items()}
        avoid = {provider_id(p) for p in (a.avoid if a.avoid is not None else saved.get('avoid', []))}
        exclude = {provider_id(p) for p in (a.exclude if a.exclude is not None else saved.get('exclude', []))}
        if (avoid | exclude) - providers:
            raise ValueError('unknown provider in avoid/exclude')
        steps = a.steps.split(',') if a.steps else []
        steps = [s.strip().lower() for s in steps]
        if len(steps) > 1000:
            raise ValueError('at most 1000 advisory steps per invocation')
        orchestrator_family = None
        if a.family and a.orchestrator_model:
            raise ValueError('pass either --family or --orchestrator-model, not both')
        if a.family:
            orchestrator_family = resolve_family(cfg, a.family)
        elif a.orchestrator_model:
            orchestrator_family = resolve_family(cfg, a.orchestrator_model)
        raw_fallbacks = a.fallback_family if a.fallback_family is not None else saved.get('fallback_families', [])
        fallbacks = [resolve_family(cfg, f) for f in raw_fallbacks]
        valid_families = known_families(cfg)
        if orchestrator_family is not None and orchestrator_family not in valid_families:
            raise ValueError(f'unknown orchestrator family: {orchestrator_family}')
        unknown_fb = [f for f in fallbacks if f not in valid_families]
        if unknown_fb:
            raise ValueError('unknown fallback family: ' + ', '.join(unknown_fb))
        now = time.time()
        snap = snapshot(cfg, sets, now=now, read_caches=a.read_local_usage)
        plan, notes = allocate(
            cfg, snap, steps, avoid, exclude,
            set(allowed) if allowed is not None else None,
            orchestrator_family=orchestrator_family,
            fallback_families=fallbacks,
            allow_cross_family=a.allow_cross_family,
            now=now,
        )
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        ap.error(str(e))
    policy = 'same-family-default' if orchestrator_family else 'cross-family-unscoped'
    result = {
        'usage': snap,
        'notes': notes,
        'assignments': plan,
        'routing_policy': {
            'mode': policy,
            'orchestrator_family': orchestrator_family,
            'fallback_families': fallbacks,
            'allow_cross_family': a.allow_cross_family,
        },
        'workflow_preferences': profile.get('workflow_preferences', {}),
        'advisory': 'Quota estimates, not cost, availability, or authorization guarantees',
    }
    if a.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        print(result['advisory'])
        if orchestrator_family:
            print('Routing policy:', json.dumps(result['routing_policy']))
        if result['workflow_preferences']:
            print('Workflow preferences (not authorization):', json.dumps(result['workflow_preferences']))
        for p, s in snap.items():
            print(p, json.dumps(s, allow_nan=False))
        for p, n in notes.items():
            print(p, '; '.join(n))
        for step in plan:
            print(json.dumps(step, allow_nan=False))


if __name__ == '__main__':
    main()
