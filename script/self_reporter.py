import os
import time
import socket
import requests
import pyodbc
from datetime import datetime

from dotenv import load_dotenv

load_dotenv(override=True)

NODE_NAME = os.getenv("NODE_NAME", "sql_node")
NODE_IP = os.getenv("NODE_IP", "127.0.0.1")
DB_PASSWORD = os.getenv("MSSQL_PASSWORD")
CONSUL_INTERNAL_PORT = os.getenv("CONSUL_INTERNAL_PORT")
CONSUL_URL = f'http://consul_server:{CONSUL_INTERNAL_PORT}/v1/agent/service/register'

# NGUYÊN TẮC CỐT LÕI: ID chứa Timestamp khởi động -> Sống lại = Node mới hoàn toàn
BOOT_TIME = int(time.time())
UNIQUE_NODE_ID = f"{NODE_NAME}_{BOOT_TIME}"

def get_sql_role():
    """Kiểm tra trực tiếp SQL Server local xem đang giữ vai trò gì"""
    conn_str = (f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                f"SERVER={NODE_IP},1433;DATABASE=master;"
                f"UID=sa;PWD={DB_PASSWORD};"
                "TrustServerCertificate=yes;Timeout=3;")
    try:
        with pyodbc.connect(conn_str, autocommit=True) as conn:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT rs.role_desc 
                    FROM sys.dm_hadr_availability_replica_states rs
                    JOIN sys.availability_replicas ar ON rs.replica_id = ar.replica_id
                    WHERE ar.replica_server_name = @@SERVERNAME OR ar.replica_server_name = ?
                """, (NODE_NAME,))
                row = cursor.fetchone()
                if row:
                    return "mssql-primary" if row[0] == "PRIMARY" else "mssql-replica"
                return "mssql-none" # Mặc định ban đầu nếu port mở nhưng chưa cấu hình AG
    except Exception:
        return None # SQL Server đang sập hoặc chưa khởi động xong

def register_to_consul():
    print(f"🚀 [Self-Reporter] Đang khởi tạo định danh: {UNIQUE_NODE_ID}")
    last_role = None
    is_first_run = True
    
    while True:
        current_role = get_sql_role()
        
        if current_role:
            # 🔴 SỬA ĐỔI 3: Chỉ bắn API lên Consul nếu là lần đầu chạy HOẶC Vai trò bị thay đổi
            if is_first_run or current_role != last_role:
                try:
                    real_container_ip = socket.gethostbyname(NODE_IP)
                    print(f"🔍 [DNS] Đã phân giải {NODE_IP} thành IP thật: {real_container_ip}")
                except Exception as dns_err:
                    print(f"⚠️ Không thể phân giải DNS cho {NODE_IP}, dùng tạm giá trị gốc. Lỗi: {dns_err}")
                    real_container_ip = NODE_IP
                    
                payload = {
                    "ID": UNIQUE_NODE_ID,      
                    "Name": current_role,      # Khớp tuyệt đối với config HAProxy DNS (_mssql-primary / _mssql-replica)
                    "Address": real_container_ip,
                    "Port": 1433,
                    "Meta": {
                        "host_port": os.getenv("OUT_PORT"), # Thêm dòng này
                        "container_name": os.getenv("CONTAINER_NAME")
                    },
                    "Check": {
                        "TCP": f"{NODE_IP}:1433",
                        "Interval": "5s",
                        "Timeout": "2s",
                        "DeregisterCriticalServiceAfter": "30s"
                    }
                }
                try:
                    # Endpoint chuẩn của Consul Agent để đăng ký dịch vụ
                    res = requests.put(CONSUL_URL, json=payload, timeout=3)
                    
                    if res.status_code == 200:
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ Thay đổi trạng thái thành công! Vai trò hiện tại: {current_role}")
                        last_role = current_role
                        is_first_run = False  # Đã kích hoạt thành công lần đầu
                except Exception as e:
                    print(f"❌ Lỗi kết nối Consul API tại {CONSUL_URL}: {e}")
        else:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ⏳ SQL Server cục bộ chưa sẵn sàng (Sập hoặc đang khởi động). Đang đợi...")
            # Nếu SQL sập, cứ để mặc cho Consul TCP Check tự báo đỏ, Sidecar không cần hủy register để tránh mất dấu vết.
            
        time.sleep(5)

if __name__ == "__main__":
    register_to_consul()
    