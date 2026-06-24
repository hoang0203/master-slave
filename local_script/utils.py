import re

import pyodbc
import requests


from jinja2 import Environment

def render_sql(sql_home: Environment, template_name: str, context: dict) -> str:
    """
    template_name: Tên file sql (ví dụ: 'backup.sql')
    context: Dictionary chứa các tham số (ví dụ: {'db_name': 'my_db', 'path': '/tmp/a.bak'})
    """
    template = sql_home.get_template(template_name)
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
                
def get_sql_nodes_from_consul(server_type: list, port="8500"):
    """
    Hỏi Consul xem có những node nào đang báo danh.
    Vì ban đầu chưa cấu hình cụm, tất cả các node sẽ tự đăng ký là 'mssql-none'.
    """
    
    try:
        nodes_info = []
        for type in server_type:
            url = f"http://localhost:{port}/v1/catalog/service/{type}"
            res = requests.get(url, timeout=3)
            if res.status_code == 200:
                consul_nodes = res.json()
                
                for node in consul_nodes:
                    nodes_info.append({
                        "port": node.get("ServiceMeta", {}).get("host_port"),
                        "server": node.get("ServiceMeta", {}).get("container_name")
                    })
        return nodes_info
    except Exception as e:
        print(f"❌ Lỗi kết nối Consul API: {e}")
    return []
