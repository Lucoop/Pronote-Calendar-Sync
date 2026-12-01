import re
import urllib.request


def publish(topic, priority, kind, token=None):
    if not re.fullmatch(r'[A-Za-z0-9_-]{32,64}', topic):
        raise ValueError('invalid topic')
    msg = 'Votre emploi du temps Pronote a changé. Le calendrier sera actualisé lors de sa prochaine synchronisation.' if kind == 'change' else 'La synchronisation nécessite une vérification.'
    headers = {
        'Content-Type': 'text/plain; charset=utf-8',
        'Title': 'Calendrier',
        'Priority': str(priority),
        'Tags': 'calendar',
        'Cache': 'no',
    }
    if token:
        headers['Authorization'] = 'Bearer ' + token
    request = urllib.request.Request(
        f'https://ntfy.sh/{topic}', data=msg.encode('utf-8'),
        headers=headers, method='POST')
    with urllib.request.urlopen(request, timeout=15) as r:
        if not 200 <= r.status < 300:
            raise RuntimeError('ntfy failed')
