import json,urllib.request,re

def publish(topic,priority,kind,token=None):
    if not re.fullmatch(r'[A-Za-z0-9_-]{32,64}',topic): raise ValueError('invalid topic')
    msg='Une mise à jour est disponible. Lancez votre raccourci de synchronisation.' if kind=='change' else 'La synchronisation nécessite une vérification.'
    body=json.dumps({'topic':topic,'title':'Calendrier','message':msg,'priority':priority,'tags':['calendar'],'cache':False}).encode()
    headers={'Content-Type':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    with urllib.request.urlopen(urllib.request.Request('https://ntfy.sh',data=body,headers=headers),timeout=15) as r:
        if not 200<=r.status<300: raise RuntimeError('ntfy failed')
