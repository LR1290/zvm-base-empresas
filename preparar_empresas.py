"""Prepara a base de "Buscar empresas" (fora do pacote da extensão): lê os ZIPs mensais dos Dados Abertos do CNPJ (Receita Federal) e grava
um arquivo por estado, em blocos por atividade (CNAE principal), que a extensão lê aos pedaços (HTTP Range) sem baixar o resto.

Uso: python -I qa/tools/preparar_empresas.py <pasta-dos-zips> <pasta-de-saida> <AAAA-MM> [--uf MG,SP] [--proc 6] [--excluir lista.txt] [--baixar <URL do mês>]
Com --baixar, cada ZIP é baixado só na hora de ler e apagado em seguida (cabe na máquina grátis do GitHub: base_empresas/).
Entram só estabelecimentos ATIVOS, no Brasil, com telefone ou e-mail. Ficam FORA: Empresário Individual e MEI (natureza 213-5, a pessoa física
responde pelo cadastro) e os CNPJs da lista de exclusão (pedidos de remoção, um por linha). Número no formato de CPF dentro do nome é apagado.

Formato <UF>.zemp: b'ZVMEMP1\\n' + uint32 LE (tamanho do índice) + índice (JSON gzip) + blocos (TSV UTF-8 gzip).
Índice: {v, uf, month, total, cnaes:{codigo:[[início, tamanho, linhas, município menor, município maior, sha256 (16 hex)], …]}}; início conta depois do índice.
Linha: cnpj, nome, razão social (se diferente), município (código da Receita), telefone 1, telefone 2, e-mail, bairro, endereço, CEP, início (AAAAMMDD),
porte, quantas empresas do estado usam o telefone 1 (só quando 3 ou mais: costuma ser o contador). '~' antes do telefone = nono dígito acrescentado."""
import collections, gzip, hashlib, io, json, multiprocessing as mp, os, re, shutil, struct, sys, time, urllib.error, urllib.request, zipfile, zlib
BUCKETS, BLOCK, MAGIC = 64, 4000, b'ZVMEMP1\n'
CPF = re.compile(r'[\s.\-/]*(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)'); CTRL = re.compile(r'[\x00-\x1f\x7f-\x9f]+'); MAIL = re.compile(r'^[^\s@;,]{1,64}@[^\s@;,]+\.[a-z]{2,}$')
def fetch(url, path):
    """Baixa retomando de onde parou; desiste depois de 12 quedas seguidas sem avançar."""
    idle = 0
    while True:
        have = os.path.getsize(path) if os.path.exists(path) else 0
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'Range':f'bytes={have}-', 'User-Agent':'zvm-base-empresas'}), timeout=120) as r:
                part = r.status == 206; total = int(r.headers['Content-Range'].split('/')[1]) if part else int(r.headers.get('Content-Length') or 0)
                with open(path, 'ab' if part else 'wb') as f: shutil.copyfileobj(r, f, 1 << 20)
            if not total or os.path.getsize(path) == total: return
        except urllib.error.HTTPError as e:
            if e.code == 416 and have: return
            if e.code in (401, 403, 404): raise
        except OSError: pass   # queda de rede: tenta de novo
        idle = 0 if os.path.exists(path) and os.path.getsize(path) > have else idle + 1
        if idle > 11: raise RuntimeError('download interrompido: ' + url)
        time.sleep(min(120, 5 * 2 ** idle))
def rows(path, width, bad):
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as f:   # zipfile confere o CRC no fim da leitura
        for line in io.BufferedReader(f, 1 << 22):
            c = line.rstrip(b'\r\n')[1:-1].split(b'";"')
            if len(c) == width: yield c
            else: bad[0] += 1
def phone(ddd, num):
    ddd, num = ddd.strip().lstrip(b'0'), num.strip()
    if len(ddd) != 2 or not ddd.isdigit() or b'0' in ddd or not num.isdigit(): return b''
    num = num.lstrip(b'0')
    if len(set(num)) < 2: return b''
    if len(num) == 9 and num[:1] == b'9': return b'55' + ddd + num
    if len(num) == 8 and num[:1] in b'2345': return b'55' + ddd + num
    if len(num) == 8: return b'~55' + ddd + b'9' + num
    return b''
def split_est(a):
    path, tmp, i, url = a; bad = [0]; seen = kept = 0
    if url: fetch(url, path)
    out = [open(f'{tmp}/e{i}_{b}', 'wb', 1 << 18) for b in range(BUCKETS)]
    for c in rows(path, 30, bad):
        seen += 1
        if c[5] != b'02' or c[19] == b'EX': continue
        t1, t2 = phone(c[21], c[22]), phone(c[23], c[24])
        if not t1: t1, t2 = t2, b''
        mail = c[27].strip().lower()
        if not t1 and b'@' not in mail: continue
        kept += 1
        out[zlib.crc32(c[0]) % BUCKETS].write(b'\x01'.join((c[0], c[1] + c[2], c[4], c[19], c[20], c[11], t1, b'' if t2 == t1 else t2, mail, c[17], c[13] + b' ' + c[14] + b', ' + c[15], c[18], c[10])).replace(b'\n', b' ') + b'\n')
    for f in out: f.close()
    if url: os.remove(path)
    return i, seen, kept, bad[0]
def split_emp(a):
    path, tmp, i, url = a; bad = [0]; seen = 0
    if url: fetch(url, path)
    out = [open(f'{tmp}/m{i}_{b}', 'wb', 1 << 18) for b in range(BUCKETS)]
    for c in rows(path, 7, bad):
        seen += 1; out[zlib.crc32(c[0]) % BUCKETS].write(b'\x01'.join((c[0], b'' if c[2] == b'2135' else c[1] or b'-', c[5])) + b'\n')
    for f in out: f.close()
    if url: os.remove(path)
    return i, seen, bad[0]
def text(b): return CTRL.sub(' ', b.decode('latin-1')).strip()
def join(a):
    tmp, b, drop = a; emp = {}; st = collections.Counter(); outs = {}
    for n in sorted(os.listdir(tmp)):
        if re.fullmatch(rf'm\d+_{b}', n):
            with open(f'{tmp}/{n}', 'rb') as f:
                for l in f: k, r, p = l.rstrip(b'\n').split(b'\x01'); emp[k] = (r, p)
            os.remove(f'{tmp}/{n}')
    for n in sorted(os.listdir(tmp)):
        if re.fullmatch(rf'e\d+_{b}', n):
            with open(f'{tmp}/{n}', 'rb') as f:
                for l in f:
                    c = l.rstrip(b'\n').split(b'\x01'); e = emp.get(c[0])
                    if e is None: st['sem_empresa'] += 1; continue
                    if not e[0]: st['individual'] += 1; continue
                    cnpj = (c[0] + c[1]).decode('latin-1')
                    if cnpj in drop: st['removida'] += 1; continue
                    razao = CPF.sub(' ', text(e[0])).strip(); fantasia = CPF.sub(' ', text(c[2])).strip(); name = fantasia if len(fantasia) > 1 else razao
                    mail = text(c[8]); mail = mail if MAIL.match(mail) else ''
                    if not c[6] and not mail: st['sem_contato'] += 1; continue
                    uf = c[3].decode(); st['ok'] += 1
                    if uf not in outs: outs[uf] = open(f'{tmp}/u_{uf}_{b}', 'w', encoding='utf-8', newline='\n')
                    outs[uf].write('\t'.join((text(c[5]), text(c[4]), name[:120], cnpj, (razao if razao != name else '')[:120], c[6].decode(), c[7].decode(), mail[:120], text(c[9])[:60], text(c[10]).strip(' ,')[:120], text(c[11]), text(c[12]), text(e[1]))) + '\n')
            os.remove(f'{tmp}/{n}')
    for f in outs.values(): f.close()
    return st
def write_uf(a):
    tmp, out, uf, month = a; data = []; parts = [n for n in os.listdir(tmp) if n.startswith(f'u_{uf}_')]
    for n in parts:
        with open(f'{tmp}/{n}', encoding='utf-8', newline='\n') as f: data += f.read().split('\n')[:-1]
    data.sort(); uses = collections.Counter(l.split('\t', 6)[5] for l in data); uses.pop('', None)
    cnaes, blocks, off, cur, buf = {}, [], 0, None, []
    def flush():
        nonlocal off, buf
        if not buf: return
        raw = gzip.compress('\n'.join(x for _, x in buf).encode(), 9, mtime=0)
        cnaes.setdefault(cur, []).append([off, len(raw), len(buf), buf[0][0], buf[-1][0], hashlib.sha256(raw).hexdigest()[:16]]); blocks.append(raw); off += len(raw); buf = []
    for l in data:
        cnae, tom, name, cnpj, razao, t1, *rest = l.split('\t')
        if cnae != cur or len(buf) >= BLOCK: flush(); cur = cnae
        n = uses.get(t1, 0); buf.append((tom, '\t'.join((cnpj, name, razao, tom, t1, *rest, str(n) if n >= 3 else ''))))
    flush()
    index = gzip.compress(json.dumps({'v':1, 'uf':uf, 'month':month, 'total':len(data), 'cnaes':cnaes}, separators=(',', ':')).encode(), 9, mtime=0)
    path = f'{out}/{uf}.zemp'; h = hashlib.sha256(); size = 0
    with open(path, 'wb') as f:
        for p in (MAGIC, struct.pack('<I', len(index)), index, *blocks): f.write(p); h.update(p); size += len(p)
    for n in parts: os.remove(f'{tmp}/{n}')
    return uf, {'size':size, 'total':len(data), 'sha256':h.hexdigest()}
def main():
    src, out, month = sys.argv[1:4]; opt = dict(zip(sys.argv[4::2], sys.argv[5::2])); proc = int(opt.get('--proc', 6)); t0 = time.time()
    assert re.fullmatch(r'20\d\d-\d\d', month); os.makedirs(out, exist_ok=True); tmp = os.path.join(out, '_tmp'); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    drop = {re.sub(r'\W', '', l).upper() for l in open(opt['--excluir'], encoding='utf-8')} - {''} if '--excluir' in opt else set()
    log = lambda *a: print(f'[{time.time() - t0:6.0f}s]', *a, flush=True)
    web = opt.get('--baixar', '').rstrip('/'); os.makedirs(src, exist_ok=True)
    pick = lambda p: [(os.path.join(src, n), tmp, re.search(r'\d+', n)[0], web and f'{web}/{n}') for n in ([f'{p}{i}.zip' for i in range(10)] if web else sorted(os.listdir(src))) if re.fullmatch(p + r'\d+\.zip', n)]
    est, emp = pick('Estabelecimentos'), pick('Empresas'); assert est and emp, 'faltam os ZIPs'
    with mp.Pool(proc) as pool:
        bad = seen = kept = 0
        for i, s, k, b in pool.imap_unordered(split_est, est): seen += s; kept += k; bad += b; log('estabelecimentos', i, s, 'ativos com contato', k, 'linhas fora do formato', b)
        for i, s, b in pool.imap_unordered(split_emp, emp): bad += b; log('empresas', i, s, 'linhas fora do formato', b)
        st = collections.Counter()
        for s in pool.imap_unordered(join, [(tmp, b, drop) for b in range(BUCKETS)]): st.update(s)
        log('cruzamento', dict(st))
    ufs = sorted({n.split('_')[1] for n in os.listdir(tmp)}); only = set(opt.get('--uf', '').split(',')) - {''}; files = {}
    with mp.Pool(min(3, proc)) as pool:
        for uf, info in pool.imap_unordered(write_uf, [(tmp, out, u, month) for u in ufs if not only or u in only]): files[uf] = info; log(uf, info['total'], f"{info['size'] / 1e6:.1f} MB")
    json.dump({'v':1, 'month':month, 'source':'Receita Federal do Brasil, Dados Abertos do CNPJ', 'files':dict(sorted(files.items()))}, open(f'{out}/empresas.json', 'w', encoding='utf-8'), separators=(',', ':'))
    shutil.rmtree(tmp, ignore_errors=True)
    log('FIM', 'lidos', seen, 'fora do formato', bad, 'publicados', sum(f['total'] for f in files.values()), f"{sum(f['size'] for f in files.values()) / 1e6:.0f} MB")
if __name__ == '__main__': main()
