import csv
import yaml
import json
from psycopg.rows import dict_row


def read_data(conn):
    with conn.cursor(row_factory=dict_row) as c:
        c.execute('SELECT * FROM promis_db.ref_class')
        alldata = c.fetchall()
        cols = []
        data = []
        for a in alldata:
            for k in a.keys():
                if k not in cols and k != 'id':
                    cols.append(k)
        for a in alldata:
            data.append([a.get(c) for c in cols])
    return cols, data

def read_config(filename):
    cf_data = []
    cols = []
    with open(filename, 'rt') as f2:
        cls_data = yaml.safe_load(f2)
        # get columns
        for c1 in cls_data:
            for col in c1.keys():
                if col not in cols:
                    cols.append(col)
        # get data
        for c2 in cls_data:
            rec_data = []
            for c in cols:
                col_data = c2.get(c)
                if isinstance(col_data, dict):
                    rec_data.append(json.dumps(col_data))
                else:
                    rec_data.append(col_data)
            cf_data.append(tuple(rec_data))
    return cols, cf_data

def find_index(arr,item):
    for ia,i in enumerate(arr):
        if i == item:
            return ia
    return -1

def upload_file_to_table(conn, filename, schema_name, tablename):
    cols, cf_data = read_config(filename)
    col_str = ','.join([f'"{c}"' for c in cols])
    sub_str = ','.join(['%s' for _ in cols])
    query = f'INSERT INTO {schema_name}.{tablename}({col_str}) VALUES ({sub_str})'

    with conn.cursor() as c:
        c.executemany(c, query, cf_data)
        conn.commit()
        print(f'Imported {len(cf_data)} rows to {schema_name}.{tablename}.')

def upload_csv(conn, filename, schema_name, tablename):
    # loading span data into memory
    with open(filename, 'rt') as f1:
        reader = csv.reader(f1, delimiter='\t')
        columns = list(next(reader))
        columns_str = ','.join(columns)
        sub_str = ','.join(['%s' for _ in columns])
        with conn.cursor() as curs:
            stmt = f"INSERT INTO {schema_name}.{tablename}({columns_str}) VALUES ({sub_str})"
            data = [a for a in reader]
            curs.executemany(curs, stmt, data)
            conn.commit()
            print(f'Imported {len(data)} rows to {schema_name}.{tablename}.')
