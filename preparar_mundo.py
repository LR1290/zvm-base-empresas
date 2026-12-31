"""Prepara a base mundial de "Buscar empresas": lê o tema Places da Overture Maps Foundation (dados abertos) e grava um arquivo por país,
que a ZVM lê aos pedaços (HTTP Range). O Brasil fica fora: ele vem da Receita Federal (preparar_empresas.py).

Uso: python preparar_mundo.py <pasta-geo de geo_mundo.py> <saida> [--paises PT,NL] [--excluir lista.txt] [--proc 4]
Entram lugares de ramos comerciais e organizações (ramos_mundo.json), com telefone ou e-mail, que não fecharam de vez e com confiança de pelo menos 0,4.
A lista de exclusão tem telefones (+351912345678) e e-mails, um por linha.

Formato <PAÍS>.zemp: b'ZVMMUN1\\n' + uint32 LE (tamanho do índice) + índice (JSON gzip) + blocos (gzip). Início conta depois do índice.
Índice: {v, cc, month, total, dial, regions:[[total, oeste, sul, leste, norte, bloco] ou 0 na ordem de geo/<PAÍS>.json], post:{cut, parts:{1º caractere:bloco}},
kinds:{ramo:[[início, tamanho, linhas, cidade menor, cidade maior, sha256 (16 hex)], …]}}; bloco = [início, tamanho, sha256]. Cidade = 'RRR:CCCCC' (região, número na região).
Bloco de cidades: JSON [[número, nome, lat, lon, empresas], …]. Bloco de códigos postais: JSON [[prefixo, lat, lon, empresas, 'cidade cidade …'], …].
Linha: nome, cidade, telefone 1, telefone 2, e-mail, site, endereço, código postal, 1 se menos confirmada, quantas empresas do país usam o telefone 1 (só com 3 ou mais).
Telefone: dígitos com o código do país; 'm' na frente = celular, 'u' = o país não distingue celular de fixo."""
import argparse, collections, duckdb, gzip, hashlib, json, multiprocessing as mp, numpy as np, os, re, shapely, struct, time, urllib.request
MAGIC, BLOCK, CELL = b'ZVMMUN1\n', 4000, .005
# A mesma cidade em inglês e na língua do país (sem acento, minúsculas): fica uma só.
SAME = {'PT':'lisbon=lisboa oporto=porto', 'NL':"the_hague=den_haag 's-gravenhage=den_haag s-gravenhage=den_haag", 'ES':'seville=sevilla saragossa=zaragoza', 'IT':'rome=roma milan=milano naples=napoli turin=torino florence=firenze venice=venezia genoa=genova padua=padova',
  'DE':'munich=munchen muenchen=munchen cologne=koln koeln=koln nuremberg=nurnberg nuernberg=nurnberg hanover=hannover', 'AT':'vienna=wien', 'CH':'geneva=geneve lucerne=luzern', 'BE':'brussels=bruxelles brussel=bruxelles antwerp=antwerpen ghent=gent bruges=brugge',
  'CZ':'prague=praha pilsen=plzen', 'PL':'warsaw=warszawa cracow=krakow', 'DK':'copenhagen=københavn', 'SE':'gothenburg=goteborg', 'RU':'moscow=москва moskva=москва saint_petersburg=санкт-петербург st_petersburg=санкт-петербург st._petersburg=санкт-петербург',
  'UA':'kyiv=київ kiev=київ', 'GR':'athens=αθηνα thessaloniki=θεσσαλονικη', 'RO':'bucharest=bucuresti', 'RS':'belgrade=beograd', 'MX':'mexico_city=ciudad_de_mexico', 'BG':'sofia=софия', 'FI':'helsingfors=helsinki', 'CO':'bogota,_d.c.=bogota', 'MA':'marrakesh=marrakech'}
def last_release():
    r = urllib.request.urlopen('https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/', timeout=60).read().decode()
    return sorted(re.findall(r'<Prefix>release/([0-9.-]+)/</Prefix>', r))[-1]
def connect(path, mem, threads):
    d = duckdb.connect(path); d.execute(f"set memory_limit='{mem}GB'; set threads={threads}; set enable_progress_bar=false; set preserve_insertion_order=false"); return d
CLEAN = r"trim(regexp_replace({}, '[\x00-\x1f\x7f-\x9f\s]+', ' ', 'g'))"
def extract(rel, out, kinds, only):
    d = connect(f'{out}/x.db', 11, 4); d.execute("install httpfs; load httpfs; set s3_region='us-west-2'")
    d.execute('create table k(fine varchar, basic varchar, kind varchar)'); d.executemany('insert into k values (?,?,?)', [[f, '', c] for f, c in kinds['fine'].items()] + [['', b, c] for b, c in kinds['basic'].items()])
    where = f"and addresses[1].country in ({','.join(repr(c) for c in only)})" if only else ''
    d.execute(f"""copy (select p.cc, coalesce(a.kind, b.kind) kind, p.* exclude (cc, fine, basic) from (
      select addresses[1].country cc, taxonomy.primary fine, basic_category basic, names.primary nm, addresses[1].freeform addr, addresses[1].locality loc, addresses[1].postcode pc,
        phones[1] t1, phones[2] t2, lower(emails[1]) mail, websites[1] web, confidence conf, bbox.xmin x, bbox.ymin y
      from read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*')
      where (len(phones) > 0 or len(emails) > 0) and confidence >= .4 and coalesce(operating_status, 'open') <> 'permanently_closed' and names.primary is not null and addresses[1].country is not null
        and addresses[1].country <> 'BR' {where}) p left join k a on a.fine = p.fine left join k b on b.basic = p.basic where coalesce(a.kind, b.kind) is not null)
      to '{out}/p' (format parquet, compression zstd, partition_by (cc), overwrite_or_ignore)""")
    d.close(); os.remove(f'{out}/x.db')
def regions_of(cc, geo, cells):
    """Número da região de cada quadradinho de 500 m: o polígono que o contém ou, na beira do mar, o mais próximo."""
    if not os.path.exists(f'{geo}/{cc}.wkb'): return np.zeros(len(cells), int), 1
    polys = np.array(shapely.get_parts(shapely.from_wkb(open(f'{geo}/{cc}.wkb', 'rb').read()))); pts = shapely.points(cells[:, 0], cells[:, 1]); tree = shapely.STRtree(polys)
    out = np.full(len(cells), -1); shapely.prepare(polys); i, j = tree.query(pts, predicate='intersects'); out[i] = j; miss = np.flatnonzero(out < 0)
    if len(miss): out[miss] = tree.nearest(pts[miss])
    return out, len(polys)
def phone_kinds(prefixes):
    import phonenumbers as pn; T, out = pn.PhoneNumberType, []
    for p, n in prefixes:
        try: t = pn.number_type(pn.parse('+' + p + '2345', None))
        except pn.NumberParseException: t = None
        out.append((p, n, 'm' if t == T.MOBILE else 'u' if t == T.FIXED_LINE_OR_MOBILE else ''))
    return out
def country(a):
    cc, geo, out, month, drop, mem = a; import phonenumbers as pn; t0 = time.time(); db = f'{out}/{cc}.db'; d = connect(db, mem, 2 if mem > 3 else 1); q = d.execute
    q('create table drops(v varchar)')
    if drop: d.executemany('insert into drops values (?)', [[v] for v in drop])
    q(f"""create table a as select kind, left({CLEAN.format('nm')}, 120) nm, left({CLEAN.format("coalesce(addr,'')")}, 160) addr, left({CLEAN.format("coalesce(loc,'')")}, 60) loc,
      upper(regexp_replace(coalesce(pc,''), '[^0-9A-Za-z]', '', 'g')) pn, left({CLEAN.format("coalesce(pc,'')")}, 14) pc,
      case when regexp_matches(t1, '^\\+[0-9]{{8,15}}$') then substr(t1, 2) end t1, case when regexp_matches(t2, '^\\+[0-9]{{8,15}}$') and t2 <> t1 then substr(t2, 2) end t2,
      case when regexp_matches(mail, '^[^\\s@;,]{{1,64}}@[^\\s@;,]+\\.[a-z]{{2,}}$') then mail end mail,
      left(regexp_replace(regexp_replace(coalesce(web,''), '^https?://(www\\.)?', '', 'i'), '[?#\\s].*$|/$', '', 'g'), 100) web, conf, x, y,
      cast(floor(x/{CELL}) as int) cx, cast(floor(y/{CELL}) as int) cy from read_parquet('{out}/p/cc={cc}/*.parquet')""")
    q("delete from a where nm = '' or (t1 is null and t2 is null and mail is null) or mail in (from drops) or t1 in (from drops) or t2 in (from drops)"); q('update a set t1 = t2, t2 = null where t1 is null and t2 is not null')
    n = q('select count(*) from a').fetchone()[0]
    if n < 20: d.close(); os.remove(db); return cc, None
    c = q('select distinct cx, cy from a').fetchnumpy(); cells = np.stack([c['cx'], c['cy']], 1).astype(int); reg, many = regions_of(cc, geo, (cells + .5) * CELL)
    rt = {'cx':cells[:, 0], 'cy':cells[:, 1], 'r':reg}; d.register('rv', __import__('pandas').DataFrame(rt)); q('create table rg as from rv')
    # Cidade: o nome mais comum entre as grafias iguais sem acento; com menos de 3 empresas vai para "outras" (número 0) e o nome fica no endereço.
    q("""create table b as select a.* exclude (cx, cy), r, case when regexp_matches(loc, '\\p{L}') then lower(strip_accents(loc)) else '' end lk from a join rg using (cx, cy)""")
    for pair in SAME.get(cc, '').split(): old, new = (v.replace('_', ' ') for v in pair.split('=')); d.execute('update b set lk = ? where lk = ?', [new, old])
    q("""create table c as select r, lk, row_number() over (partition by r order by lk) i, coalesce(mode(loc) filter (where loc <> upper(loc) and loc <> lower(loc) and lower(strip_accents(loc)) = lk), mode(loc) filter (where loc <> upper(loc)), mode(loc)) nm, round(median(y),3) la, round(median(x),3) lo, count(*) n from b where lk <> '' group by r, lk having count(*) >= 3""")
    q("create table pk as select distinct left(t1, len(t1)-4) p, len(t1) n from b where t1 is not null"); pk = phone_kinds(q('from pk').fetchall())
    if pk: d.register('pv', __import__('pandas').DataFrame(pk, columns=['p', 'n', 'm']))
    q('create table ph as ' + ('from pv' if pk else "select '' p, 0 n, '' m")); q('create table sh as select t1, count(*) k from b where t1 is not null group by t1 having count(*) >= 3')
    q("""create table z as select kind, printf('%03d:%05d', b.r, coalesce(c.i, 0)) ck, b.r, b.nm, x, y, pn, conf, concat_ws(chr(9), b.nm, printf('%03d:%05d', b.r, coalesce(c.i, 0)), coalesce(ph.m, '') || coalesce(b.t1, ''), coalesce(t2, ''),
        coalesce(mail, ''), web, case when c.i is null and loc <> '' and not contains(addr, loc) then trim(addr || ', ' || loc, ', ') else addr end, pc, case when conf < .6 then '1' else '' end, coalesce(cast(sh.k as varchar), '')) line
      from b left join c on c.r = b.r and c.lk = b.lk left join ph on ph.p = left(b.t1, len(b.t1)-4) and ph.n = len(b.t1) left join sh on sh.t1 = b.t1
      qualify row_number() over (partition by lower(b.nm), coalesce(b.t1, mail), b.r, coalesce(c.i, 0) order by conf desc) = 1""")
    total = q('select count(*) from z').fetchone()[0]; tmp = f'{out}/{cc}.blk'; pos = 0; kinds = {}
    with open(tmp, 'wb') as f:
        def put(raw):
            nonlocal pos; z = gzip.compress(raw, 7, mtime=0); f.write(z); s = [pos, len(z), hashlib.sha256(z).hexdigest()[:16]]; pos += len(z); return s
        cur = q('select kind, ck, line from z order by kind, ck, nm'); buf = []; now = None
        def flush():
            if buf: s = put('\n'.join(l for _, l in buf).encode()); kinds.setdefault(now, []).append([s[0], s[1], len(buf), buf[0][0], buf[-1][0], s[2]]); buf.clear()
        while rows := cur.fetchmany(50000):
            for k, ck, line in rows:
                if k != now or len(buf) >= BLOCK: flush(); now = k
                buf.append((ck, line))
        flush(); regs = [0] * many; js = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':')).encode()
        towns = collections.defaultdict(list)
        for r, i, nm, la, lo, k in q('select r, i, nm, la, lo, n from c order by r, n desc').fetchall(): towns[r].append([i, nm.title() if nm.isupper() and len(nm) > 3 else nm, la, lo, k])
        for r, k, w, s, e, nn in q('select r, count(*), quantile_cont(x,.02), quantile_cont(y,.02), quantile_cont(x,.98), quantile_cont(y,.98) from z group by r').fetchall(): regs[r] = [k, *(round(v, 2) for v in (w, s, e, nn)), put(js(towns[r]))]
        # Código postal: o prefixo mais longo que ainda dá até 45 mil grupos (no Reino Unido, a primeira metade do código).
        cut = 0; ok = "regexp_matches(pn, '[0-9]') and len(pn) between 3 and 9"; group = 'left(pn, greatest(2, len(pn)-3))' if cc == 'GB' else ''
        if not group:
            for cut in range(7, 1, -1):
                if q(f'select count(distinct left(pn,{cut})) from z where {ok}').fetchone()[0] <= 45000: break
            group = f'left(pn,{cut})'
        parts = collections.defaultdict(list)
        for g, la, lo, k, cs in q(f"select {group} g, round(median(y),3), round(median(x),3), count(*), string_agg(distinct ck, ' ') from z where {ok} group by g order by g").fetchall(): parts[g[0]].append([g, la, lo, k, cs])
        post = {'cut':cut, 'parts':{k:put(js(v)) for k, v in sorted(parts.items())}}
    frame = [round(v, 2) for v in q('select quantile_cont(x,.02), quantile_cont(y,.02), quantile_cont(x,.98), quantile_cont(y,.98) from z').fetchone()]
    index = gzip.compress(js({'v':1, 'cc':cc, 'month':month, 'total':total, 'dial':str(pn.country_code_for_region(cc) or ''), 'regions':regs, 'post':post, 'kinds':kinds}), 9, mtime=0); path = f'{out}/{cc}.zemp'
    with open(path, 'wb') as f, open(tmp, 'rb') as g:
        f.write(MAGIC + struct.pack('<I', len(index)) + index)
        while part := g.read(1 << 22): f.write(part)
    mob = q("select count(*) from z where split_part(line, chr(9), 3) like 'm%'").fetchone()[0]; d.close(); os.remove(tmp); os.remove(db)
    print(f'{cc} {n}->{total} regiões {sum(1 for r in regs if r)}/{many} cidades {sum(map(len, towns.values()))} postais {sum(map(len, parts.values()))}(corte {cut}) celulares {mob} índice {len(index)//1024}k arquivo {os.path.getsize(path)/1e6:.1f} MB {time.time()-t0:.0f}s', flush=True)
    return cc, [[total, os.path.getsize(path), *frame], [i for i, x in enumerate(regs) if x]]
def main():
    p = argparse.ArgumentParser(); p.add_argument('geo'); p.add_argument('out'); p.add_argument('--paises', default=''); p.add_argument('--excluir'); p.add_argument('--proc', type=int, default=4); p.add_argument('--versao'); a = p.parse_args()
    os.makedirs(a.out, exist_ok=True); rel = a.versao or last_release(); month = rel[:7]; t0 = time.time(); kinds = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ramos_mundo.json'), encoding='utf-8'))
    drop = [l.strip().lower().lstrip('+') for l in open(a.excluir, encoding='utf-8') if l.strip()] if a.excluir else []
    print('Overture', rel, flush=True); extract(rel, a.out, kinds, [c for c in a.paises.split(',') if c]); print(f'lido em {time.time()-t0:.0f}s', flush=True)
    size = lambda c: sum(os.path.getsize(f'{a.out}/p/cc={c}/{f}') for f in os.listdir(f'{a.out}/p/cc={c}')); ccs = sorted((d[3:] for d in os.listdir(f'{a.out}/p') if re.fullmatch('cc=[A-Z]{2}', d)), key=size, reverse=True)
    big, rest = [c for c in ccs if size(c) > 250e6], [c for c in ccs if size(c) <= 250e6]; res = dict(country((c, a.geo, a.out, month, drop, 11)) for c in big)   # os maiores, um por vez com a memória toda
    with mp.Pool(a.proc) as pool: res.update(pool.imap_unordered(country, [(c, a.geo, a.out, month, drop, 3) for c in rest]))
    res = {c:v for c, v in sorted(res.items()) if v}; __import__('shutil').rmtree(f'{a.out}/p')
    # Mapa da tela: só países e regiões com empresas, com o quadro de cada país (o Brasil entra pelo contorno; as empresas dele vêm da Receita).
    write = lambda p, o: (os.makedirs(os.path.dirname(p), exist_ok=True), open(p, 'w', encoding='utf-8', newline='\n').write(json.dumps(o, ensure_ascii=False, separators=(',', ':')) + '\n'))
    write(f'{a.out}/mapa/countries.json', [[k, cont, res[k][0][0] if k in res else 0, res[k][0][2:] if k in res else [], rings] for k, cont, rings in json.load(open(f'{a.geo}/paises.json', encoding='utf-8')) if k in res or k == 'BR'])
    for k, (_, has) in res.items():
        if os.path.exists(f'{a.geo}/{k}.json'): write(f'{a.out}/mapa/regions/{k}.json', [r for r in json.load(open(f'{a.geo}/{k}.json', encoding='utf-8')) if r[0] in set(has)])
    res = {k:v for k, (v, _) in res.items()}; write(f'{a.out}/mundo.json', {'v':1, 'month':month, 'release':rel, 'countries':res})
    print('países', len(res), 'empresas', sum(v[0] for v in res.values()), f'{sum(v[1] for v in res.values())/1e9:.2f} GB, maior {max(v[1] for v in res.values())/1e9:.2f} GB, {time.time()-t0:.0f}s')
if __name__ == '__main__': main()
