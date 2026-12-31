"""Opt-in bridge for structured OpenClaw questions during a ClawChat turn."""
import json
import shlex
import subprocess
import time


def gateway(method, params):
    result = subprocess.run(
        ['openclaw', 'gateway', 'call', method, '--params', json.dumps(params),
         '--timeout', '8000', '--json'], capture_output=True, text=True,
        timeout=12, check=True)
    return json.loads(result.stdout)


def form_for(record):
    questions = record['questions']
    if not 1 <= len(questions) <= 3:
        return None
    form = []
    for q in questions:
        if (q.get('isSecret') or q.get('questionId') == 'required_action'
                or any(k in q for k in ('secretStore', 'secretStoreExisting', 'resource',
                                        'url', 'answerFormat', 'defaultAnswers'))):
            return None
        options = q['options']
        if not 1 <= len(options) <= 10:
            return None
        choices = []
        for opt in options:
            if any(k in opt for k in ('resourceUri', 'preview', 'thumbnail')):
                return None
            choice = {'label': opt['label']}
            if opt.get('description'):
                choice['description'] = opt['description']
            choices.append(choice)
        if len({o['label'].strip() for o in choices}) != len(choices):
            return None
        form.append({'question': q['question'], 'options': choices,
                     'multiSelect': bool(q.get('multiSelect')), 'other': q.get('isOther') is True})
    return {'questions': form}


def answers_for(record, reply):
    questions = record['questions']
    if not isinstance(reply, list) or len(reply) != len(questions):
        raise ValueError('Unexpected answer count')
    answers = {}
    for q, selected in zip(questions, reply):
        values = {o['label']: o.get('value', o['label']) for o in q['options']}
        if (not isinstance(selected, list) or not selected
                or not q.get('multiSelect') and len(selected) != 1
                or any(not isinstance(v, str) or not v.strip() for v in selected)
                or len(set(selected)) != len(selected)):
            raise ValueError('Invalid selection')
        if any(label not in values for label in selected):
            if q.get('isOther') is not True or len(selected) != 1:
                raise ValueError('Custom answer not permitted')
            answers[q['questionId']] = [selected[0].strip()]
        else:
            answers[q['questionId']] = [values[label] for label in selected]
    return {'id': record['id'], 'answers': {'answers': answers}}


def pending(record, sid, since):
    return (record.get('sessionKey') == sid and record.get('status') == 'pending'
            and record['createdAtMs'] >= since and record['expiresAtMs'] > time.time()*1000)


def forward(record, form, done, deadline):
    ttl = int(min(record['expiresAtMs']/1000, deadline) - time.time())
    if ttl < 1 or done.is_set():
        return
    result = subprocess.run(
        ['ring', 'ask', '--json', '--ttl', f'{ttl}s'], input=json.dumps(form),
        capture_output=True, text=True, timeout=ttl+5, check=True)
    if done.is_set():
        return
    params = answers_for(record, json.loads(result.stdout))
    resolve(record, params, done, deadline)


def resolve(record, params, done=None, deadline=float('inf')):
    current = gateway('question.get', {'id': record['id']})['question']
    if ((done is None or not done.is_set()) and time.time() < deadline and current == record
            and pending(current, record['sessionKey'], record['createdAtMs'])):
        if gateway('question.resolve', params)['status'] != 'answered':
            raise ValueError('Not answered')
        return True
    return False


def watch(sid, since, done, notice):
    seen = set()
    warned = False
    deadline = since/1000 + 600
    while not done.wait(3) and time.time() < deadline:
        try:
            for record in gateway('question.list', {})['questions']:
                if done.is_set():
                    return
                if not pending(record, sid, since) or record['id'] in seen:
                    continue
                seen.add(record['id'])
                form = form_for(record)
                if form:
                    forward(record, form, done, deadline)
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
            if not done.is_set() and not warned:
                notice('Blink question unavailable. Check OpenClaw for pending questions.')
                warned = True


def display(record):
    lines = []
    for q in record['questions']:
        lines.append(q['question'] + (' (select several)' if q.get('multiSelect') else ''))
        for i, opt in enumerate(q['options'], 1):
            detail = opt.get('description')
            lines.append(f"{i}. {opt['label']}" + (f" — {detail}" if detail else ''))
        if q.get('isOther') is True:
            lines.append('Other — /answer other <your text>' if len(record['questions']) == 1
                         else 'Other — use "other:your text" instead of a number')
    lines.append('Use /answer ' + ' '.join('1,2' if q.get('multiSelect') and len(q['options'])>1 else '1'
                                         for q in record['questions']) + ' (example)')
    return '\n'.join(lines)


def numbered(record, text):
    if len(record['questions']) == 1 and text.split(None, 1)[:1] == ['other']:
        parts = text.split(None, 1)
        groups = ['other:' + (parts[1] if len(parts) == 2 else '')]
    else:
        groups = shlex.split(text)
    if len(groups) != len(record['questions']):
        raise ValueError('One group per question')
    reply = []
    for q, group in zip(record['questions'], groups):
        if group.startswith('other:'):
            if q.get('isOther') is not True:
                raise ValueError('Fixed choices only')
            reply.append([group[6:]])
            continue
        options = {str(i): o['label'] for i, o in enumerate(q['options'], 1)}
        reply.append([options[n] for n in group.split(',')])
    return answers_for(record, reply)


def poll(queue):
    while True:
        try:
            queue.put(gateway('question.list', {})['questions'])
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
            queue.put(None)
        time.sleep(4)


def active(records, keys):
    result = {}
    for r in records:
        try:
            key = r['sessionKey']
            if key in keys and pending(r, key, 0) and form_for(r):
                result.setdefault(key, r)
        except (KeyError, TypeError, AttributeError):
            continue
    return result
