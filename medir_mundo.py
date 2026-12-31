"""Mede a base aberta de lugares da Overture Maps, sem publicar nada: por país, quantos têm telefone, e-mail, CEP e estado; e os ramos."""
import duckdb, re, urllib.request
r = urllib.request.urlopen('https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/', timeout=60).read().decode()
rel = sorted(re.findall(r'<Prefix>release/([0-9.-]+)/</Prefix>', r))[-1]; print('versão', rel, flush=True)
d = duckdb.connect('m.db'); d.execute("install httpfs; load httpfs; set s3_region='us-west-2'; set memory_limit='11GB'; set enable_progress_bar=false")
d.execute(f"""create table p as select addresses[1].country c, addresses[1].region r, addresses[1].postcode<>'' as cep, addresses[1].locality<>'' as cid, len(phones)>0 as f, left(phones[1],1)='+' as e164, len(emails)>0 as m, len(websites)>0 as w,
 confidence q, operating_status st, basic_category k, sources[1].dataset ds from read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*')""")
def show(t, q):
    print('\n##', t); 
    for x in d.execute(q).fetchall(): print('\t'.join('' if v is None else str(v) for v in x))
ok = "st is distinct from 'permanently_closed'"
show('país: total, tel, e164, email, contato, contato com CEP, com cidade, com estado, conf>=.5, conf>=.7', f"select c,count(*),count_if(f),count_if(e164),count_if(m),count_if(f or m),count_if((f or m) and cep),count_if((f or m) and cid),count_if((f or m) and r is not null),count_if((f or m) and q>=.5),count_if((f or m) and q>=.7) from p where {ok} group by 1 order by 2 desc")
show('situação', 'select st,count(*) from p group by 1'); show('fonte', 'select ds,count(*),count_if(f or m) from p group by 1 order by 2 desc')
show('ramo com contato', f"select k,count(*) n from p where (f or m) and {ok} group by 1 order by 2 desc")
