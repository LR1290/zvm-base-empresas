"""Atualiza a base mundial sozinho: vê a versão mais nova da Overture Maps e, se ainda não foi publicada aqui, prepara, confere e publica.
Roda pelo GitHub Actions (.github/workflows/mundo.yml). Uso: python atualizar_mundo.py [PT,NL]  (com países, só testa).
As empresas ficam na release mundo-AAAA-MM; a release fixa `mundo` guarda só mundo.json, que diz qual é o mês. A base do Brasil continua sendo a "latest"."""
import json, os, re, subprocess, sys, urllib.request
from preparar_mundo import last_release
REPO = os.environ.get('GITHUB_REPOSITORY', 'LR1290/zvm-base-empresas'); ONLY = (sys.argv[1] if len(sys.argv) > 1 else '').strip().upper(); OUT = 'saida'
def gh(*args, ok=False): return subprocess.run(['gh', *args], check=not ok, capture_output=True, text=True, encoding='utf-8').stdout
LICENSES = '''Fonte: Overture Maps Foundation, tema Places, versão {rel}. https://overturemaps.org
Os dados foram filtrados e reorganizados para a ZVM: só lugares comerciais e organizações, com telefone ou e-mail, divididos por país.

Partes desta base vêm de Meta, Microsoft, BrightQuery, Uberall, PinMeTo, Krick, DAC, Birdeye, RenderSEO e OpenTravel, sob CDLA-Permissive-2.0
(https://cdla.dev/permissive-2-0/), de AllThePlaces, sob CC0 1.0, e da Foursquare, sob Apache License 2.0
(https://www.apache.org/licenses/LICENSE-2.0): Copyright 2024 Foursquare Labs, Inc. All rights reserved. Foursquare data was transformed to the Overture schema.
Divisões dos mapas: Natural Earth, domínio público.

Pedir a retirada de uma empresa: abra uma issue neste repositório com o telefone (com o código do país) ou o e-mail dela.
'''
def main():
    rel = last_release(); month = rel[:7]
    try:
        with urllib.request.urlopen(f'https://github.com/{REPO}/releases/download/mundo/mundo.json', timeout=60) as r: old = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code != 404: raise
        old = None
    print('Overture:', rel, '| publicado aqui:', old and old['month'], flush=True)
    again = os.environ.get('REFAZER') == 'true'   # mesma versão, preparada de novo
    if not ONLY and old and month <= old['month'] and not again: return print('Nada a fazer.')
    drop = set()
    for x in json.loads(gh('issue', 'list', '-R', REPO, '--state', 'all', '--limit', '1000', '--json', 'title,body')):
        text = f"{x['title']}\n{x['body']}"; drop |= {re.sub(r'\D', '', v) for v in re.findall(r'\+\d[\d ().-]{7,20}\d', text)[:50]} | {v.lower() for v in re.findall(r'[^\s<>()@,;:"]+@[^\s<>()@,;:"]+\.[A-Za-z]{2,}', text)[:50]}
    open('excluir_mundo.txt', 'w', encoding='utf-8').write('\n'.join(sorted(drop)))
    subprocess.run([sys.executable, '-u', 'geo_mundo.py', 'geo'], check=True)
    subprocess.run([sys.executable, '-u', 'preparar_mundo.py', 'geo', OUT, '--paises', ONLY, '--excluir', 'excluir_mundo.txt', '--versao', rel], check=True)
    new = json.load(open(f'{OUT}/mundo.json', encoding='utf-8')); total = sum(v[0] for v in new['countries'].values()); print('Empresas:', total, '| removidas a pedido:', len(drop))
    if ONLY: return print('Teste: nada publicado.')
    bad = [f'{c}: arquivo de 2 GB ou mais' for c, v in new['countries'].items() if v[1] >= 2 ** 31]
    if not old and (len(new['countries']) < 200 or total < 3e7): bad.append('menos países ou empresas que o esperado')
    for c, o in (old or {'countries':{}})['countries'].items():
        n = new['countries'].get(c)
        if o[0] > 2000 and (not n or not .75 <= n[0] / o[0] <= 1.4): bad.append(f'{c}: {o[0]} para {n and n[0]}')
    if bad: sys.exit('NÃO publicado, a base parece incompleta: ' + '; '.join(bad))
    tag = f'mundo-{month}'; tags = [r['tagName'] for r in json.loads(gh('release', 'list', '-R', REPO, '--limit', '100', '--json', 'tagName'))]
    open(f'{OUT}/LICENCAS.txt', 'w', encoding='utf-8').write(LICENSES.format(rel=rel)); files = [f'{OUT}/{n}' for n in sorted(os.listdir(OUT)) if n.endswith('.zemp')] + [f'{OUT}/LICENCAS.txt']
    if tag in tags: gh('release', 'delete', tag, '-R', REPO, '--yes')   # sobra de um envio interrompido, ou o mesmo mês preparado de novo a pedido
    gh('release', 'create', tag, '-R', REPO, '--draft', '--latest=false', '--title', f'Mundo {month}', '--notes', f'{total} empresas em {len(new["countries"])} países. Overture Maps {rel}. Licenças em LICENCAS.txt.')
    for i in range(0, len(files), 25): gh('release', 'upload', tag, *files[i:i + 25], '-R', REPO, '--clobber')
    gh('release', 'edit', tag, '-R', REPO, '--draft=false', '--latest=false')
    if 'mundo' not in tags: gh('release', 'create', 'mundo', '-R', REPO, '--latest=false', '--title', 'Mundo: mês publicado', '--notes', 'A ZVM lê mundo.json para saber o mês. Os arquivos ficam em mundo-AAAA-MM.')
    gh('release', 'upload', 'mundo', f'{OUT}/mundo.json', '-R', REPO, '--clobber')   # só agora a ZVM passa a usar o mês novo
    for t in sorted(t for t in tags if re.fullmatch(r'mundo-20\d\d-\d\d', t) and t != tag)[:-1]: gh('release', 'delete', t, '-R', REPO, '--yes', '--cleanup-tag')   # fica o mês anterior, para quem está com a tela aberta
    print('Publicado:', tag)
if __name__ == '__main__': main()
