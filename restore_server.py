import argparse
import os
import re
import sys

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
HA_INPUT_PORT = os.getenv("HA_INPUT_PORT")

STEP = ['step1','step2','step3','step4','step5','step6']

SQL_HOME = Environment(loader=FileSystemLoader('sql\\manual\\restore_server'))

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
                print(conn_str)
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
    # Khởi tạo Parser nhận tham số từ Command Line
    parser = argparse.ArgumentParser(description="Script để config server mới.")
    parser.add_argument(
        "--sv", 
        type=str, 
        help="Tên server cần add (VD: sql_node4)",
        default=None
    )
    
    parser.add_argument(
        "--p", 
        type=int, # Để kiểu int vì port là số nguyên
        help="Cổng kết nối của server mới (VD: 14334)",
        default=None
    )
    
    args = parser.parse_args()
    if args.sv==None or args.p==None:
        sys.exit()
        
    old_server = args.sv
    old_port = args.p
    
    servers = SERVER_LIST.split(";")
    ports = PORT_LIST.split(";")
    
    online_servers = []
    conn_strs = []
    username = 'sa'
    server = f'localhost,{HA_INPUT_PORT}'
    database = "master"
    
    main_conn = (
            f"DRIVER={{ODBC Driver 17 for SQL Server}};"
            f"SERVER={server};DATABASE={database};"
            f"UID={username};PWD={MSSQL_PASSWORD};"
            "TrustServerCertificate=yes;"
        )
    
    old_conn = (
            f"DRIVER={{ODBC Driver 17 for SQL Server}};"
            f"SERVER=localhost,{old_port};DATABASE={database};"
            f"UID={username};PWD={MSSQL_PASSWORD};"
            "TrustServerCertificate=yes;"
        )
    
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
            context = {
                        'CLUSTER_NAME': CLUSTER_NAME
                    }
            sql = render_sql(f'{folder}/{folder}.sql', context)
            execute_query(sql, old_conn)
        
        elif folder == 'step2':
            context = {
                        'DB_NAME': DB_NAME
                    }
            sql = render_sql(f'{folder}/{folder}.sql', context)
            execute_query(sql, old_conn)
        
        elif folder == 'step3':
            try:
                conn = pyodbc.connect(main_conn)
                cursor = conn.cursor()
                cursor.execute(f"SELECT * FROM {DB_NAME}.dbo.vw_create_restore_database_query")
                query = cursor.fetchone()[0]
            except:
                query = ''
            finally:
                conn.close()
                
            if query == '':
                context = {
                            'DB_NAME': DB_NAME,
                            'DOCKER_SHARE_PATH': DOCKER_SHARE_PATH
                        }
                sql = render_sql(f'{folder}/{folder}.sql', context)
            else:
                sql = query
                
            execute_query(sql, old_conn)
        
        elif folder == 'step4':
            context = {
                        'MSSQL_PASSWORD': MSSQL_PASSWORD, 
                        "SERVER": old_server, 
                        "DOCKER_SHARE_PATH": DOCKER_SHARE_PATH
                    }
            sql = render_sql(f'{folder}/{folder}.sql', context)
            execute_query(sql, old_conn)
                        
        elif folder == 'step5':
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
                   
        elif folder == 'step6':
            context = {
                        'CLUSTER_NAME': CLUSTER_NAME,
                        "SERVER": old_server, 
                        'DB_NAME': DB_NAME
                    }
            
            sql = render_sql(f'{folder}/master.sql', context)
            execute_query(sql, main_conn)

            sql = render_sql(f'{folder}/slave.sql', context)
                    
            execute_query(sql, old_conn)
