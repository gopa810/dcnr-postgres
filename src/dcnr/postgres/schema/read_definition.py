import yaml
from . import localdir
import os
import re
from .pg_datatype_alias import normalize_pg_datatype as normalize_dtype


attributes = [
    ('primary', 'PRIMARY'),
    ('trig_upd_now', 'AUT1'),
    ('unique', 'UNIQUE'),
    ('index', 'INDEX'),
    ('nullable', 'NOT NULL', False),
    ('nullable', 'NULL')
]

def ppp(prop, prefix, target, table, colname, suffix):
    item_name = f'{table}_{colname}_{suffix}'
    if prop == prefix:
        target[item_name] = [colname]
    elif prop.startswith(prefix + '('):
        m = re.search(prefix + '\(([\w]+)\)', prop)
        if m is not None:
            idx_name = m[1]
            item_name = f'{table}_{idx_name}_{suffix}'
            if item_name in target:
                target[item_name].append(colname)
            else:
                target[item_name] = [colname]

def pps(prop, target):
    if prop.startswith('AUTOINC('):
        m = re.search('AUTOINC\(([\w\.]+)\)', prop)
        if m is not None:
            target['default'] = f"nextval('{m[1]}'::regclass)"
            target['nullable'] = False
    if prop.startswith('FOREIGN('):
        m = re.search('FOREIGN\(([\w\.]+)\)', prop)
        if m is not None:
            target['fk'].append(str(m[1]))
    if prop.startswith('DEFAULT:'):
        target['default'] = prop[8:]
    if prop.startswith('TRIGGER:'):
        target['triggers'].append(prop[8:])
    if prop.startswith('JIDX:'):
        target['json_index'].append(prop[5:])

def get_full_path(schema_name):
    return os.path.join(localdir.get_local_directory(), 'schemas', schema_name, 'definition.yaml')

def check_file(schema_name):
    return os.path.exists(get_full_path(schema_name))

def read_def_add_foreign_keys(td, table, colname, data):
    for fk in data:
        fk = f'{table}.{fk}'.split('.')
        td['f_keys'].append({
            't_table': fk[-2],
            't_column': fk[-1],
            's_table': table,
            's_column': colname,
            'name': f'{table}_{colname}_fk'
        })

def read_def_read_table(table, columns):
    td = {
        'columns': {},
        'indexes': {},
        'constraints': {
            'PRIMARY KEY': {},
            'UNIQUE': {},
            'CHECK': {}
        },
        'f_keys': [],
        'triggers': {},
        'init_data': None
    }
    for colname, props in columns.items():
        if colname == '__triggers':
            td['triggers'] = props
            continue
        if colname == '__data':
            td['init_data'] = props
            continue
        props = props.replace('NOT NULL', 'NOTNULL').split(' ')
        coldef = {
            'triggers': [],
            'json_index': [],
            'fk': [],
            'nullable': True
        }
        coldef['dtype'] = normalize_dtype(props.pop(0))
        td['columns'][colname] = coldef
        for prop in props:
            ppp(prop, 'PRIMARY', td['constraints']['PRIMARY KEY'], table, colname, 'pk')
            ppp(prop, 'UNIQUE', td['constraints']['UNIQUE'], table, colname, 'un')
            ppp(prop, 'INDEX', td['indexes'], table, colname, 'idx')
            pps(prop, coldef)
            if prop in ['NOTNULL', 'PRIMARY']:
                coldef['nullable'] = False
            if prop == 'NULL':
                coldef['nullable'] = True
        read_def_add_foreign_keys(td, table, colname, coldef['fk'])
    return td

def read_definition(schema_file):
    data2 = {}
    schema_data = {
        'name': schema_file,
        'sequences': [],
        'functions': []
    }
    with open(schema_file, 'r') as f1:
        data = yaml.safe_load(f1)
        if 'schema' in data:
            schema_data = data['schema']
        if 'tables' in data:
            for table, columns in data['tables'].items():
                data2[table] = read_def_read_table(table, columns)


    return data2, schema_data

#print(json.dumps(read_definition(), indent=4))
