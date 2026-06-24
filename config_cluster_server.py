import os
import re

import pyodbc
import requests


from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader

from local_script.utils import render_sql, execute_query, get_sql_nodes_from_consul


load_dotenv(override=True)

DB_NAME = os.getenv("DB_NAME")
MSSQL_PASSWORD = os.getenv("MSSQL_PASSWORD")
DOCKER_SHARE_PATH = os.getenv("DOCKER_SHARE_PATH")
CLUSTER_NAME = os.getenv("CLUSTER_NAME")
CONSUL_EXTERNAL_PORT = os.getenv("CONSUL_EXTERNAL_PORT")

STEP = ['step1','step2','step3','step4']

SQL_HOME = Environment(loader=FileSystemLoader('sql\manual\setup'))


if __name__ == "__main__":
    print("🔍 Đang hỏi tổng đài Consul để lấy danh sách SQL Node...\n" + "-"*55)
    server_type = ['mssql-none']
    nodes = get_sql_nodes_from_consul(server_type=server_type, port=CONSUL_EXTERNAL_PORT)
    online_servers = []
    conn_strs = []
    # get all connection strings
    for pair in nodes:
        server = pair['server']
        port = pair['port']
        conn_str =f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER=localhost,{port};DATABASE=master;UID=sa;PWD={MSSQL_PASSWORD};TrustServerCertificate=yes;"
        try:
            conn = pyodbc.connect(conn_str, timeout=2)
            conn.close()
            conn_strs.append(conn_str)
            online_servers.append(server)
        except Exception:
            print(f'No connection to {server}:{port}')

    for folder in STEP:
        
        if folder == 'step1':
            for server, conn_str in zip(online_servers, conn_strs):
                context = {
                            'MSSQL_PASSWORD': MSSQL_PASSWORD, 
                            "SERVER": server, 
                            "DOCKER_SHARE_PATH": DOCKER_SHARE_PATH
                        }
                sql = render_sql(SQL_HOME, f'{folder}/{folder}.sql', context)
                execute_query(sql, conn_str)
        
        elif folder == 'step2':
            for server, conn_str in zip(online_servers, conn_strs):
                others = [x for x in online_servers if x != server]
                for another in others:
                    context = {
                                'MSSQL_PASSWORD': MSSQL_PASSWORD, 
                                "SERVER": another, 
                                "DOCKER_SHARE_PATH": DOCKER_SHARE_PATH
                            }
                    sql = render_sql(SQL_HOME, f'{folder}/{folder}.sql', context)
                    execute_query(sql, conn_str)
                    
        elif folder == 'step3':
            conn_str = conn_strs[0]
            context = {
                        'DB_NAME': DB_NAME,
                        "DOCKER_SHARE_PATH": DOCKER_SHARE_PATH
                    }
            sql = render_sql(SQL_HOME, f'{folder}/{folder}.sql', context)
            execute_query(sql, conn_str)
                   
        elif folder == 'step4':
            for (idx, server), conn_str in zip(enumerate(online_servers), conn_strs):
                context = {
                            'CLUSTER_NAME': CLUSTER_NAME,
                            "servers": online_servers, 
                            'DB_NAME': DB_NAME
                        }
                if idx == 0:
                    sql = render_sql(SQL_HOME, f'{folder}/master.sql', context)
                else:
                    sql = render_sql(SQL_HOME, f'{folder}/slave.sql', context)
                    
                execute_query(sql, conn_str)
