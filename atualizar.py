"""Atualiza a base sozinho: vê o mês mais novo dos Dados Abertos do CNPJ na Receita Federal e, se ainda não foi publicado aqui, baixa, prepara,
confere e publica. Roda pelo GitHub Actions (.github/workflows/atualizar.yml). Uso: python atualizar.py [--testar]  (--testar não publica)."""
import json, os, re, subprocess, sys, tempfile, urllib.request
BASE = 'https://arquivos.receitafederal.gov.br/public.php/dav/files/YggdBLfdninEJX9/'
REPO = os.environ.get('GITHUB_REPOSITORY', 'LR1290/zvm-base-empresas')
ZIPS = {f'{k}{i}.zip' for k in ('Empresas', 'Estabelecimentos') for i in range(10)}
MESES = 'Janeiro Fevereiro Março Abril Maio Junho Julho Agosto Setembro Outubro Novembro Dezembro'.split()
CNPJ = re.compile(r'(?<![0-9A-Z])[0-9A-Z]{2}\.?[0-9A-Z]{3}\.?[0-9A-Z]{3}/?[0-9A-Z]{4}-?\d{2}(?![0-9A-Z])')

def names(url):
    req = urllib.request.Request(url, method='PROPFIND', headers={'Depth':'1', 'User-Agent':'zvm-base-empresas'})
    with urllib.request.urlopen(req, timeout=120) as r: return re.findall(r'<d:href>[^<]*?/([^/<]+)/?</d:href>', r.read().decode('utf-8'))
def gh(*args): return subprocess.run(['gh', *args], check=True, capture_output=True, text=True, encoding='utf-8').stdout
def complete(month): return ZIPS <= set(names(BASE + month + '/'))
def output(**kv):
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f: f.writelines(f'{k}={v}\n' for k, v in kv.items())

def problems(new, old):
    """Motivos para NÃO publicar: estado faltando, ou total que muda demais de um mês para o outro (sinal de arquivo incompleto)."""
    out = [f'{uf}: sumiu' for uf in old['files'] if uf not in new['files']]
    for uf, o in old['files'].items():
        n = new['files'].get(uf)
        if n and not 0.85 <= n['total'] / o['total'] <= 1.25: out.append(f"{uf}: {o['total']} para {n['total']}")
        if n and n['size'] >= 2 ** 31: out.append(f'{uf}: arquivo de 2 GB ou mais')
    return out

def main():
    test = '--testar' in sys.argv
    months = sorted(m for m in names(BASE) if re.fullmatch(r'20\d\d-(0[1-9]|1[0-2])', m)); assert months, 'a Receita mudou o endereço ou o formato da lista'
    month = next((m for m in reversed(months) if complete(m)), None); assert month, 'nenhum mês completo'
    with urllib.request.urlopen(f'https://github.com/{REPO}/releases/latest/download/empresas.json', timeout=120) as r: old = json.load(r)
    print('Receita:', months[-1], '| completo:', month, '| publicado aqui:', old['month'], flush=True)
    if month <= old['month'] and not test: print('Nada a fazer.'); return output(publicado='nao')
    # Pedidos de remoção: qualquer CNPJ escrito numa issue (aberta ou fechada) fica fora, junto com os de excluir.txt.
    drop = {l.strip() for l in open('excluir.txt', encoding='utf-8')} if os.path.exists('excluir.txt') else set()
    for x in json.loads(gh('issue', 'list', '-R', REPO, '--state', 'all', '--limit', '1000', '--json', 'title,body')): drop |= set(CNPJ.findall(f"{x['title']}\n{x['body']}".upper())[:50])
    with tempfile.TemporaryDirectory(dir=os.environ.get('RUNNER_TEMP')) as tmp:
        out, lista = os.path.join(tmp, 'base'), os.path.join(tmp, 'excluir.txt')
        with open(lista, 'w', encoding='utf-8') as f: f.write('\n'.join(sorted(drop)))
        subprocess.run([sys.executable, 'preparar_empresas.py', os.path.join(tmp, 'zips'), out, month, '--proc', '4', '--excluir', lista, '--baixar', BASE + month], check=True)
        with open(os.path.join(out, 'empresas.json'), encoding='utf-8') as f: new = json.load(f)
        total = lambda b: sum(f['total'] for f in b['files'].values())
        print('Empresas:', total(old), '->', total(new), '| removidas a pedido:', len(drop), flush=True)
        bad = problems(new, old)
        if bad: sys.exit('NÃO publicado, a base parece incompleta: ' + '; '.join(bad))
        if test: print('Teste: tudo certo, nada publicado.'); return output(publicado='nao')
        files = [os.path.join(out, n) for n in sorted(os.listdir(out)) if n == 'empresas.json' or n.endswith('.zemp')]
        title = f'{MESES[int(month[5:]) - 1]} de {month[:4]}'
        if month in gh('release', 'list', '-R', REPO, '--limit', '100', '--json', 'tagName'): gh('release', 'delete', month, '-R', REPO, '--yes')   # sobra de um envio interrompido (nunca a publicada: o mês é mais novo)
        # Rascunho até todos os arquivos subirem: quem usa a ZVM só vê a base inteira.
        gh('release', 'create', month, *files, '-R', REPO, '--draft', '--title', title, '--notes', f'Dados Abertos do CNPJ, Receita Federal, {title.lower()}. {total(new)} estabelecimentos ativos com contato.')
        gh('release', 'edit', month, '-R', REPO, '--draft=false', '--latest')
        with open('HISTORICO.md', 'a', encoding='utf-8') as f: f.write(f'- {title}: {total(new)} estabelecimentos\n')
        print('Publicado:', title); output(publicado='sim', mes=month)
if __name__ == '__main__': main()
