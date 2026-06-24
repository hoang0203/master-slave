import os
import time
import socket
import sys

import docker
import pyodbc


from dotenv import load_dotenv

load_dotenv(override=True)

# Khởi tạo Docker Client để gọi API cách ly mạng
try:
    docker_client = docker.from_env()
except Exception as e:
    print(f"Lỗi: Không thể kết nối Docker Daemon. Đã mount docker.sock chưa? {e}")
    sys.exit(1)

DB_PASSWORD = os.getenv("MSSQL_PASSWORD")
SERVER_LIST = os.getenv("SERVER_LIST")
GRACE_PERIOD = int(os.getenv("GRACE_PERIOD_SECONDS", 900))
CLUSTER_NAME = os.getenv("CLUSTER_NAME")

nodes = {}
for key in SERVER_LIST.split(';'):
    nodes[key] = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={key},1433;UID=sa;PWD={DB_PASSWORD};TrustServerCertificate=yes;"

# Dictionary lưu thời gian các node bị chết: { 'sql_node2': 1690001000.0 }
dead_nodes_timer = {}
primary_fail_count = 0
MAX_RETRIES = 3

def send_haproxy_command(cmd_text):
    """Helper mở socket, bắn 1 lệnh duy nhất rồi đóng để đúng chuẩn HAProxy API"""
    socket_path = "/shared_socket/haproxy.sock"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect(socket_path)
            client.sendall(f"{cmd_text}\n".encode('utf-8'))
            client.recv(1024) # Nhận phản hồi công nhận từ HAProxy để giải phóng hàng chờ
        return True
    except Exception as e:
        print(f"❌ Lỗi gửi lệnh '{cmd_text.strip()}': {e}")
        return False

def update_haproxy_routing(primary_node_name, alive_nodes):
    """
    Cập nhật trực tiếp sơ đồ định tuyến trên HAProxy qua Unix Socket.
    """
    all_nodes = [x.replace('sql_','') for x in SERVER_LIST.split(';')]
    alive_nodes_clean = [x.replace('sql_','') for x in alive_nodes] # Chuẩn hóa tên
    primary_node_name = primary_node_name.lower().strip()
    
    if primary_node_name not in all_nodes:
        print(f"❌ Tên node '{primary_node_name}' không hợp lệ trong danh sách HAProxy.")
        return False

    print(f"🔄 Đang tiến hành bẻ lái HAProxy: Xác định {primary_node_name.upper()} là Primary...")

    for node in all_nodes:
        # Trường hợp 1: Node đã chết hoặc mất kết nối -> Đóng toàn bộ
        if node not in alive_nodes_clean:
            write_state = "maint"
            read_state = "maint"
        # Trường hợp 2: Node là Primary -> Mở ghi, Đóng đọc
        elif node == primary_node_name:
            write_state = "ready"
            read_state = "maint"
        # Trường hợp 3: Node là Slave còn sống -> Đóng ghi, Mở đọc
        else:
            write_state = "maint"
            read_state = "ready"
        
        # Tạo kết nối riêng biệt cho từng cổng của từng Node để tránh Broken Pipe
        cmd_write = f"set server mssql_primary_back/{node} state {write_state}"
        send_haproxy_command(cmd_write)
        
        cmd_read = f"set server mssql_read_back/{node} state {read_state}"
        send_haproxy_command(cmd_read)
        
        print(f" -> {node}: Cổng Ghi = {write_state.upper()} | Cổng Đọc = {read_state.upper()}")
        
    print("💪 HAProxy đã cập nhật sơ đồ định tuyến mới thành công!")
    return True
    
def check_node_alive(conn_str):
    try:
        conn = pyodbc.connect(conn_str, timeout=2)
        conn.close()
        return True
    except Exception:
        return False

def get_cluster_state(alive_nodes):
    primary_node = None
    sync_slaves = []
    async_slaves = []
    
    for node in alive_nodes:
        try:
            conn = pyodbc.connect(nodes[node], timeout=2)
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    ar.replica_server_name, 
                    rs.role_desc, 
                    ar.availability_mode_desc
                FROM sys.availability_replicas ar
                JOIN sys.dm_hadr_availability_replica_states rs 
                  ON ar.replica_id = rs.replica_id
                WHERE ar.replica_server_name NOT IN (
                    SELECT ar2.replica_server_name
                    FROM sys.dm_hadr_database_replica_states drs
                    JOIN sys.availability_replicas ar2 
                      ON drs.replica_id = ar2.replica_id
                    WHERE drs.is_suspended = 1
                );
            """)
            rows = cursor.fetchall()
            conn.close()
            
            if rows:
                for row in rows:
                    server_name = row[0]
                    role = row[1]
                    mode = row[2]
                    
                    if server_name in alive_nodes:
                        if role == 'PRIMARY':
                            primary_node = server_name
                        elif role == 'SECONDARY':
                            if mode == 'SYNCHRONOUS_COMMIT':
                                sync_slaves.append(server_name)
                            else:
                                async_slaves.append(server_name)
                    break 
        except Exception:
            continue
    
    return primary_node, sync_slaves, async_slaves

def execute_sql_on_node(node, query):
    try:
        conn = pyodbc.connect(nodes[node], timeout=5)
        conn.autocommit = True
        cursor = conn.cursor()
        cursor.execute(query)
        conn.close()
        return True
    except Exception as e:
        print(f"[-] Lỗi SQL trên {node}: {e}")
        return False

def fence_network(node_target):
    """LỚP PHÒNG THỦ 2: Cắt mạng Docker ngăn Split-Brain"""
    print(f"🔒 FENCING: Đang cắt mạng container '{node_target}'...")
    try:
        network = docker_client.networks.get("sql-cluster")
        network.disconnect(node_target, force=True)
        print(f"   -> Thành công! '{node_target}' đã bị cô lập khỏi mạng.")
    except Exception as e:
        print(f"   -> Bỏ qua Fencing (Container có thể đã dừng hẳn): {e}")

def force_failover(node_target):
    print(f"!!! PHÁT LỆNH KHẨN CẤP: Ép buộc {node_target} lên nắm quyền PRIMARY.")
    query = f"ALTER AVAILABILITY GROUP [{CLUSTER_NAME}] FORCE_FAILOVER_ALLOW_DATA_LOSS;"
    if execute_sql_on_node(node_target, query):
        print(f">>> THÀNH CÔNG: Cụm đã hoạt động trở lại trên {node_target}.")
        return True
    return False

def change_sync_mode(executor_node, target_replica, mode="SYNCHRONOUS_COMMIT"):
    print(f"-> Chỉnh cấu hình Replica '{target_replica}' sang chế độ {mode}.")
    query = f"ALTER AVAILABILITY GROUP [{CLUSTER_NAME}] MODIFY REPLICA ON '{target_replica}' WITH (AVAILABILITY_MODE = {mode});"
    execute_sql_on_node(executor_node, query)

def evict_dead_replica(executor_node, target_replica):
    """Đá node chết khỏi cụm sau khi hết Grace Period"""
    print(f"❌ HẾT THỜI GIAN CHỜ ({GRACE_PERIOD}s): Đang trục xuất '{target_replica}' khỏi cụm...")
    query = f"ALTER AVAILABILITY GROUP [{CLUSTER_NAME}] REMOVE REPLICA ON '{target_replica}';"
    if execute_sql_on_node(executor_node, query):
        print(f"   -> Đã đá '{target_replica}' thành công. Giải phóng tài nguyên!")

def main():
    global primary_fail_count, dead_nodes_timer
    print("=== Watcher Automation Hub - Anti Split-Brain Edition ===")
    # Biến lưu trữ Primary của vòng lặp trước để theo dõi
    last_known_primary = None

    while True:
        all_nodes = list(nodes.keys())
        alive_nodes = [name for name, conn_str in nodes.items() if check_node_alive(conn_str)]
        dead_nodes = [n for n in all_nodes if n not in alive_nodes]
        
        # 1. CẬP NHẬT ĐỒNG HỒ GRACE PERIOD CHO CÁC NODE CHẾT
        current_time = time.time()
        for node in dead_nodes:
            if node not in dead_nodes_timer:
                dead_nodes_timer[node] = current_time
                print(f"⏳ Cảnh báo: {node} mất kết nối. Bắt đầu đếm ngược Grace Period {GRACE_PERIOD}s.")

        # Xóa các node đã sống lại khỏi danh sách đếm giờ
        for node in alive_nodes:
            if node in dead_nodes_timer:
                print(f"💚 Phục hồi: {node} đã sống lại trong thời gian ân hạn!")
                del dead_nodes_timer[node]

        primary, sync_slaves, async_slaves = get_cluster_state(alive_nodes)

        # Lưu lại primary hiện tại nếu nó còn sống
        if primary:
            last_known_primary = primary
            update_haproxy_routing(last_known_primary.replace("sql_",""), alive_nodes)
            primary_fail_count = 0 # Reset đếm ngược Failover

        state = (
            primary is not None,
            len(sync_slaves) > 0,
            len(async_slaves) > 0
        )

        print(f"[{time.strftime('%H:%M:%S')}] P: {primary} | Alive: {alive_nodes} | Dead: {dead_nodes}")

        # 2. XỬ LÝ FAILOVER NẾU PRIMARY CHẾT (STAGE 1)
        if not primary and last_known_primary in dead_nodes:
            primary_fail_count += 1
            print(f"⚠️ Primary '{last_known_primary}' không phản hồi (Lần {primary_fail_count}/{MAX_RETRIES})")
            
            if primary_fail_count >= MAX_RETRIES:
                print("🚨 XÁC NHẬN PRIMARY ĐÃ CHẾT. Kích hoạt Failover...")
                
                # BƯỚC QUAN TRỌNG NHẤT CHỐNG SPLIT-BRAIN: CÁCH LY MẠNG CỰU PRIMARY
                fence_network(last_known_primary)

                new_primary = sync_slaves[0] if sync_slaves else (async_slaves[0] if async_slaves else None)
                update_haproxy_routing(new_primary.replace("sql_",""), alive_nodes)
                
                if new_primary:
                    if force_failover(new_primary):
                        last_known_primary = new_primary
                        primary_fail_count = 0
                        # Thiết lập Sync Slave mới nếu còn
                        healthy_replicas = sync_slaves + async_slaves
                        remaining_slaves = [n for n in healthy_replicas if n != new_primary]
                        if remaining_slaves:
                            change_sync_mode(new_primary, remaining_slaves[0], "SYNCHRONOUS_COMMIT")
                        time.sleep(5)
                else:
                    print("[CRITICAL] Không còn Slave nào sống để lên thay. Sập toàn hệ thống!")

        # 3. XỬ LÝ GRACE PERIOD EVICTION (STAGE 2)
        # Chỉ Primary đang sống mới có quyền chạy lệnh REMOVE REPLICA
        if primary:
            for dead_node, time_died in list(dead_nodes_timer.items()):
                if (current_time - time_died) > GRACE_PERIOD:
                    try:
                        evict_dead_replica(primary, dead_node)
                    except Exception as e:
                        if "The availability group does not contain an availability replica with the specified name" in f'{e}':
                            print(f"   -> Đã đá '{dead_node}' thành công. Giải phóng tài nguyên!")
                        else:
                            print(f"{e}")
                    finally:
                        # Xóa khỏi timer để không gửi lệnh remove liên tục
                        del dead_nodes_timer[dead_node]

        # Xử lý Case 2 thông thường (Mất Sync Slave)
        if state == (True, False, True):
            print("[Case 2] Mất Sync Replica. Đang đôn Async lên bảo vệ cụm.")
            change_sync_mode(primary, async_slaves[0], "SYNCHRONOUS_COMMIT")

        time.sleep(5)


if __name__ == "__main__":
    main()
    