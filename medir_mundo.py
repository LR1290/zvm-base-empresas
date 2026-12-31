import duckdb, re, time, urllib.request
r = urllib.request.urlopen('https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/', timeout=60).read().decode()
rel = sorted(re.findall(r'<Prefix>release/([0-9.-]+)/</Prefix>', r))[-1]; t = time.time()
d = duckdb.connect(); d.execute("install httpfs; load httpfs; set s3_region='us-west-2'; set enable_progress_bar=false")
P = f"read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*')"
rows = d.execute(f"select taxonomy.primary k, basic_category b, count(*) n from {P} where len(phones)>0 or len(emails)>0 group by 1,2").fetchall(); print('tempo', round(time.time() - t), flush=True)
agg = {}
for k, b, n in rows: agg.setdefault(k, []).append((n, b))
print('##ramos'); print(' '.join(f'{k}={sum(n for n, _ in v)//1000}<{max(v)[1] if max(v)[1] != k else ""}' for k, v in sorted(agg.items(), key=lambda x: -sum(n for n, _ in x[1])) if sum(n for n, _ in v) >= 9000))
