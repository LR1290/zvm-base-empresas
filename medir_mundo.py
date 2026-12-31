import duckdb, re, urllib.request
r = urllib.request.urlopen('https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/', timeout=60).read().decode()
rel = sorted(re.findall(r'<Prefix>release/([0-9.-]+)/</Prefix>', r))[-1]
d = duckdb.connect('m.db'); d.execute("install httpfs; load httpfs; set s3_region='us-west-2'; set memory_limit='11GB'; set enable_progress_bar=false")
d.execute(f"""create table p as select taxonomy.primary k, basic_category b from read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*') where len(phones)>0 or len(emails)>0""")
print('##ramos'); print(' '.join(f'{k}={n//1000}<{b if b!=k else ""}' for k,b,n in d.execute("select k,mode(b),count(*) n from p group by 1 having n>=9000 order by 3 desc").fetchall()))
