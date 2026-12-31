"""Mapa das regiões de cada país (Natural Earth 1:10m e 1:50m, domínio público). Uso: python geo_mundo.py <saida>
<saida>/paises.json: [[sigla, continente, contornos simples], …]; <saida>/<PAÍS>.json: [[número, nome pt, nome en, grupo, contornos], …], na ordem que a base usa como número da
região; <saida>/<PAÍS>.wkb: os contornos exatos, para descobrir a região de cada endereço."""
import json, os, re, sys, urllib.request, shapely, numpy as np
from shapely.geometry import shape
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True); NE = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/'
get = lambda n: json.load(urllib.request.urlopen(NE + n, timeout=180))['features']
def rings(g, nd, small):
    polys = sorted((p for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and not p.is_empty), key=lambda p: -p.area); out = []
    for i, p in enumerate(polys):
        a, b, c, d = p.bounds
        if i and max(c - a, d - b) < small: continue
        q = []
        for x, y in p.exterior.coords:
            v = [round(x, nd), round(y, nd)]
            if q[-2:] != v: q += v
        if len(q) >= 8: out.append(q)
    return out
def dump(n, o):
    with open(f'{OUT}/{n}', 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False, separators=(',', ':'))
    return os.path.getsize(f'{OUT}/{n}')
prop = lambda f, *k: next((str(f['properties'][x]).strip() for x in k if f['properties'].get(x) not in (None, '', '-99', '-1', -99)), '')
cc = lambda f: prop(f, 'ISO_A2_EH', 'ISO_A2', 'iso_a2')
paises = []
for f in get('ne_50m_admin_0_countries.geojson'):
    k = cc(f)
    if len(k) != 2 or k == 'AQ': continue
    g = shape(f['geometry']); paises.append([k, prop(f, 'CONTINENT'), rings(g.simplify(.05), 2, .4)])
seen = {}
for p in paises:
    if p[0] in seen: seen[p[0]][2] += p[2]
    else: seen[p[0]] = p
paises = sorted(seen.values(), key=lambda p: p[0]); print('países', len(paises), dump('paises.json', paises), flush=True)
por = {}
for f in get('ne_10m_admin_1_states_provinces.geojson'):
    if len(cc(f)) == 2: por.setdefault(cc(f), []).append(f)
USUAL = {'Moscovo':'Moscou', 'Nova Iorque':'Nova York', 'Nova Jérsia':'Nova Jersey', 'Nova Jérsei':'Nova Jersey', 'Teerão':'Teerã', 'Amesterdão':'Amsterdã', 'Bagdade':'Bagdá', 'District of Columbia':'Washington, D.C.', 'Moskovskaya':'Região de Moscou', 'Moskva':'Moscou', 'Gorno-Altay':'República de Altai'}
def distinct(rows, fs, shapes):
    '''Duas regiões do país nunca ficam com o mesmo nome: vale o nome próprio de cada uma; se ainda repetir, a menor é a cidade.'''
    for col, city in ((1, 'cidade'), (2, 'city')):
        for turn in (0, 1, 2):
            same = {}
            for n, x in enumerate(rows): same.setdefault(x[col], []).append(n)
            for name, at in same.items():
                if len(at) < 2: continue
                at.sort(key=lambda n: -shapes[n].area)
                for k, n in enumerate(at):
                    if turn == 0: rows[n][col] = prop(fs[n], 'name', 'name_en') or name
                    elif k and turn == 1: rows[n][col] = f'{name} ({city})' if k == len(at) - 1 else f'{name} {k + 1}'
                    elif k: rows[n][col] = f'{name} {k + 1}'
    for x in rows:
        for a, b in USUAL.items(): x[1] = x[1].replace(a, b)
total = 0; big = []
for k, fs in sorted(por.items()):
    fs.sort(key=lambda f: f['properties']['adm1_code']); raw = [shapely.make_valid(shape(f['geometry'])) for f in fs]
    size = np.median([max(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) for g in raw]); tol = float(np.clip(size / 170, .003, .04))
    try: simple = shapely.coverage_simplify(raw, tol)
    except Exception as e: print(k, 'simplificação comum:', e); simple = [g.simplify(tol) for g in raw]
    other = ('name', 'name_local', 'gn_name', 'woe_name', 'name_alt', 'adm1_code'); clean = lambda s: re.sub(r'^(da|do|das|dos) ', '', s)
    group = lambda f: {'England':'Inglaterra', 'Scotland':'Escócia', 'Wales':'País de Gales', 'Northern Ireland':'Irlanda do Norte'}.get(prop(f, 'geonunit'), '') if k == 'GB' else prop(f, 'region')
    r = [[i, clean(prop(f, 'name_pt', *other)), prop(f, 'name_en', *other), group(f), rings(g, 3 if tol < .02 else 2, tol * 5)] for i, (f, g) in enumerate(zip(fs, simple))]
    distinct(r, fs, raw)
    n = dump(f'{k}.json', r); total += n; big.append((n, k, len(fs), sum(1 for x in r if not x[4]), len({x[3] for x in r})))
    with open(f'{OUT}/{k}.wkb', 'wb') as h: h.write(shapely.to_wkb(shapely.GeometryCollection(raw)))
print('regiões: total', total, ' '.join(f'{k}:{n//1000}k/{r}/{s}/{z}' for n, k, r, s, z in sorted(big, reverse=True)[:40]))
