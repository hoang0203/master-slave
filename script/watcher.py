import os
import sys
import time

import docker
import pyodbc
import requests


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
CONSUL_INTERNAL_PORT = os.getenv("CONSUL_INTERNAL_PORT")
CONSUL_URL = f'http://consul_server:{CONSUL_INTERNAL_PORT}/v1/catalog/service'

known_nodes_cache = {}

# Dictionary lưu thời gian các node bị chết: { 'sql_node2': 1690001000.0 }
dead_nodes_timer = {}
primary_fail_count = 0
MAX_RETRIES = 3

def discover_nodes_from_consul():
    """Tự động đồng bộ danh sách IP và Node từ các dịch vụ đăng ký trên Consul"""
    global known_nodes_cache
    try:
        for role in ["mssql-primary", "mssql-replica"]:
            resp = requests.get(f"{CONSUL_URL}/{role}", timeout=3)
            if resp.status_code == 200:
                for service in resp.json():
                    raw_id = service['ServiceID']
                    # Tách lấy tên gốc container (sql_node1_1719230000 -> sql_node1)
                    node_name = raw_id.rsplit('_', 1)[0]
                    node_ip = service['ServiceAddress']

                    # Sinh chuỗi kết nối động dựa trên IP Consul trả về
                    known_nodes_cache[node_name] = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={node_ip},1433;UID=sa;PWD={DB_PASSWORD};TrustServerCertificate=yes;"
    except Exception as e:
        print(f"[-] Lỗi đồng bộ danh sách từ Consul: {e}")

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
            conn = pyodbc.connect(known_nodes_cache[node], timeout=2)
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
        conn = pyodbc.connect(known_nodes_cache[node], timeout=5)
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
        # Tự động nạp node mới/cập nhật IP từ Consul
        discover_nodes_from_consul()
        
        if not known_nodes_cache:
            print("⏳ Hệ thống chưa phát hiện Node nào đăng ký trên Consul. Đang chờ...")
            time.sleep(5)
            continue
        
        all_nodes = list(known_nodes_cache.keys())
        alive_nodes = [name for name, conn_str in known_nodes_cache.items() if check_node_alive(conn_str)]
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
                        if dead_node in known_nodes_cache:
                            del known_nodes_cache[dead_node]

        # Xử lý Case 2 thông thường (Mất Sync Slave)
        if state == (True, False, True):
            print("[Case 2] Mất Sync Replica. Đang đôn Async lên bảo vệ cụm.")
            change_sync_mode(primary, async_slaves[0], "SYNCHRONOUS_COMMIT")

        time.sleep(5)


if __name__ == "__main__":
    main()
    