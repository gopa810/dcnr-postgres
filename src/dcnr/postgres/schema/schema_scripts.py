import io
import os
import logging, traceback

import os
import re


SCHEMA_TABLE = 'schema_scripts_history'

def find_sql_files(dir_path: str):
    """
    Returns a list of filenames from the `dir_path` directory,
    that match the pattern: V + (integer) + _ + (anything) + .sql.
    For example, V01_init.sql, V02_01_fix.sql, etc.
    """
    pattern = re.compile(r'^V\d+_.*\.sql$')
    matching_files = []

    for filename in os.listdir(dir_path):
        # Preskočíme priečinky, v prípade potreby:
        if os.path.isfile(os.path.join(dir_path, filename)):
            if pattern.match(filename):
                matching_files.append(filename)

    return sorted(matching_files)

def get_applied_files(curs, schema_name):
    """Creates the schema_scripts_history table if it does not exist and returns a list of applied files."""
    curs.execute(f"""-- schema_scripts_history definition

        CREATE TABLE IF NOT EXISTS {schema_name}.{SCHEMA_TABLE} (
            installed_rank serial NOT NULL,
            "version" varchar(20) NOT NULL,
            "extension" varchar(20) NOT NULL,
            "name" varchar(125) NOT NULL,
            checksum varchar(25) NOT NULL,
            apply_timestamp timestamp NULL DEFAULT now(),
            CONSTRAINT schema_scripts_history_pkey PRIMARY KEY (installed_rank)
        );""")
    curs.connection.commit()

    """Vráti zoznam názvov súborov, ktoré boli aplikované na databázu."""
    curs.execute(f"SELECT name FROM {schema_name}.{SCHEMA_TABLE};")
    return [row[0] for row in curs.fetchall()]

def apply_files(c, repo_files, applied_files, migration_scripts_dir):
    """
    Executes SQL files on the database that have not been executed yet.
    Files that were executed are in the `applied_files` argument.
    All available files are in the `repo_files` argument.
    All files are stored in the `migration_scripts_dir` directory.
    """
    new_files = [file for file in repo_files if file not in applied_files]
    new_results = io.StringIO()

    for file_ in applied_files:
        new_results.write(f'{file_}...APPLIED\n')
    
    for file_ in new_files:
        file_path = os.path.join(migration_scripts_dir, file_)
        with open(file_path, 'r') as sql_file:
            sql_script = sql_file.read()
            try:
                c.execute(sql_script)
                c.connection.commit()
                new_results.write(f'{file_}...OK\n')
            except Exception as e:
                logging.exception(f"apply_file {file_}: {e}")
                c.connection.rollback()
                new_results.write(f'{file_}...FAIL\n')
    
    return new_files, new_results.getvalue()

def write_new_files(c, new_files, schema_name):
    """Writes new files records to the database."""
    for file_ in new_files:
        c.execute(f"""INSERT INTO {schema_name}.{SCHEMA_TABLE} (version, extension, name, checksum, apply_timestamp)
            VALUES ('{file_[1:file_.index('_')]}', 'sql', '{file_}', '0', now());""")
        c.connection.commit()

def schema_scripts_apply(schema_name:str, migration_scripts_dir:str):
    from ..connection import get_connection

    """Applies database SQL scripts from directory {migration_scripts_dir}
      to the database schema {schema_name}."""
    
    try:
        with get_connection() as conn:
            with conn.cursor() as c:
                # find out what files were already applied
                applied_files = get_applied_files(c, schema_name)
                # find out what files are available
                repo_files = find_sql_files(migration_scripts_dir)
                # apply missing files
                new_files, new_results = apply_files(c, repo_files, applied_files, migration_scripts_dir)
                # write applied file names to DB
                write_new_files(c, new_files, schema_name)
        logging.warning(f"schema scripts apply:\n{new_results}")
        return 0, None, None
    except Exception as e:
        logging.exception(f"schema scripts apply: {e}")
        return -1, str(e), traceback.format_exc()
