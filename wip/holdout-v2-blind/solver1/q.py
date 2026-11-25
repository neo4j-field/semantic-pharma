import sys, duckdb, glob, os
root = "/Users/ryanknight/projects/neo4j-field/semantic-pharma/data"
con = duckdb.connect()
for p in glob.glob(root + "/databricks/*/*.parquet") + glob.glob(root + "/fabric/dbo/*.parquet"):
    name = os.path.basename(p)[:-8].lower()
    con.execute(f"create view {name} as select * from read_parquet('{p}')")
sql = open(sys.argv[1]).read() if len(sys.argv) > 1 and sys.argv[1].endswith('.sql') else sys.stdin.read()
for stmt in [s for s in sql.split(';') if s.strip()]:
    print('>>>', stmt.strip()[:200].replace('\n',' '))
    r = con.execute(stmt)
    try:
        df = r.fetchdf()
        import pandas as pd
        pd.set_option('display.width', 250); pd.set_option('display.max_rows', 500); pd.set_option('display.max_columns', 50)
        print(df.to_string())
    except Exception as e:
        print(e)
