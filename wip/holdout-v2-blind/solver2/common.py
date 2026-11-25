import duckdb
R='/Users/ryanknight/projects/neo4j-field/semantic-pharma/data/'
con=duckdb.connect()
for sch,tabs in {'databricks':{'core':['account','call_act','call_plan','ic_goal','payer_spine','prescriber','product','rep_roster','territory'],'raw_3p':['clmlns_adj','fmly_map','pathpt_lvl','rxt_wkly'],'ref':['chnl'],'biz':['mkt_def_driver']}}.items():
    for s,ts in tabs.items():
        for t in ts:
            con.execute(f"create view {t} as select * from read_parquet('{R}databricks/{s}/{t}.parquet')")
for t in ['BOM','DC','DC_INV','MATERIAL','MATERIAL_NDC_XREF','WHSLR','WHSLR_SHIP']:
    con.execute(f"create view {t.lower()} as select * from read_parquet('{R}fabric/dbo/{t}.parquet')")
def q(sql,n=200):
    print(sql.strip()); r=con.execute(sql); cols=[d[0] for d in r.description]; rows=r.fetchall()
    print(cols)
    for x in rows[:n]: print(x)
    print('rows',len(rows)); print('-----')
    return rows
