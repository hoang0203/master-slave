import os
import re

import pyodbc


from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader

load_dotenv(override=True)

PORT_LIST = os.getenv("PORT_LIST")
DB_NAME = os.getenv("DB_NAME")
MSSQL_PASSWORD = os.getenv("MSSQL_PASSWORD")
SERVER_LIST = os.getenv("SERVER_LIST")
DOCKER_SHARE_PATH = os.getenv("DOCKER_SHARE_PATH")
CLUSTER_NAME = os.getenv("CLUSTER_NAME")

STEP = ['step1','step2','step3','step4']

SQL_HOME = Environment(loader=FileSystemLoader('sql\manual\setup'))

def render_sql(template_name: str, context: dict) -> str:
    """
    template_name: Tên file sql (ví dụ: 'backup.sql')
    context: Dictionary chứa các tham số (ví dụ: {'db_name': 'my_db', 'path': '/tmp/a.bak'})
    """
    template = SQL_HOME.get_template(template_name)
    return template.render(context)

def execute_query(raw_sql: str, conn_str: str):

    # 4. Cắt kịch bản thành từng batch nhỏ (Tách theo chữ GO)
    # Regex này tìm chữ GO đứng một mình trên 1 dòng
    batches = re.split(r'(?i)^\s*GO\s*$', raw_sql, flags=re.MULTILINE)

    try:
        conn = pyodbc.connect(conn_str, autocommit=True)
        cursor = conn.cursor()

        # 5. Chạy từng batch một
        for batch in batches:
            sql_command = batch.strip()
            if sql_command: # Nếu lệnh không rỗng
                # print(f"Đang thực thi batch:\n{sql_command[:50]}...")
                print(f"Đang thực thi batch:\n{sql_command}")
                cursor.execute(sql_command)
                while cursor.nextset():
                    pass
        print("✅ Đã chạy kịch bản SQL thành công!")
        
    except Exception as e:
        print(f"❌ Lỗi khi chạy SQL: {e}")
    finally:
        if 'conn' in locals():
            conn.close()
                
                
if __name__ == "__main__":
    servers = SERVER_LIST.split(";")
    ports = PORT_LIST.split(";")
    online_servers = []
    conn_strs = []
    # get all connection strings
    for server, port in zip(servers, ports):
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
                sql = render_sql(f'{folder}/{folder}.sql', context)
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
                    sql = render_sql(f'{folder}/{folder}.sql', context)
                    execute_query(sql, conn_str)
                    
        elif folder == 'step3':
            conn_str = conn_strs[0]
            context = {
                        'DB_NAME': DB_NAME,
                        "DOCKER_SHARE_PATH": DOCKER_SHARE_PATH
                    }
            sql = render_sql(f'{folder}/{folder}.sql', context)
            execute_query(sql, conn_str)
                   
        elif folder == 'step4':
            for (idx, server), conn_str in zip(enumerate(online_servers), conn_strs):
                context = {
                            'CLUSTER_NAME': CLUSTER_NAME,
                            "servers": online_servers, 
                            'DB_NAME': DB_NAME
                        }
                if idx == 0:
                    sql = render_sql(f'{folder}/master.sql', context)
                else:
                    sql = render_sql(f'{folder}/slave.sql', context)
                    
                execute_query(sql, conn_str)
