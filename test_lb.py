import os
import threading
import time

import pyodbc


from collections import Counter

from dotenv import load_dotenv

load_dotenv(override=True)

# ================= CẤU HÌNH =================
DB_HOST = "localhost"          # IP/Domain của Load Balancer
HA_PORT = os.getenv("HA_OUTPUT_PORT")               # Port read-intent của LB
DB_NAME = os.getenv("DB_NAME")
PASSWORD = os.getenv("MSSQL_PASSWORD")

NUM_THREADS = 5                # Số luồng chạy song song
CALLS_PER_THREAD = 25          # Số lần (Kết nối -> Select -> Ngắt) mỗi luồng
                               # Tổng request = 5 x 20 = 100 requests
# ============================================

# Các biến toàn cục để thống kê (Thread-safe nhờ GIL của Python)
results_counter = Counter()
errors_counter = Counter()
print_lock = threading.Lock()

def worker(thread_id):
    conn_string = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={DB_HOST},{HA_PORT};"
        f"DATABASE={DB_NAME};"
        f"UID=sa;PWD={PASSWORD};"
        "TrustServerCertificate=yes;"
    )

    for i in range(CALLS_PER_THREAD):
        start_time = time.time()
        try:
            # 1. TẠO KẾT NỐI MỚI (Ép LB phải định tuyến lại)
            conn = pyodbc.connect(conn_string, timeout=5)
            cursor = conn.cursor()

            # 2. GỌI
            cursor.execute("SELECT @@SERVERNAME")
            server_name = cursor.fetchone()[0]

            # 3. NGẮT KẾT NỐI
            cursor.close()
            conn.close()

            elapsed = round((time.time() - start_time) * 1000, 1)
            results_counter[server_name] += 1

            with print_lock:
                print(f"[Thread-{thread_id:02d} | Req {i+1:02d}] Phản hồi từ: {server_name} ({elapsed}ms)")

        except Exception as e:
            # Lấy dòng thông báo lỗi ngắn gọn nhất
            err_msg = str(e).split('\n')[0][:80] 
            errors_counter[err_msg] += 1

            with print_lock:
                print(f"[Thread-{thread_id:02d} | Req {i+1:02d}] ❌ LỖI: {err_msg}")

        # NGHỈ ĐỆM (Rất quan trọng - xem giải thích bên dưới)
        time.sleep(0.05)


def main():
    total_planned_requests = NUM_THREADS * CALLS_PER_THREAD
    print(f"🚀 Bắt đầu bắn {total_planned_requests} requests tới LB [{DB_HOST}:{HA_PORT}]...")
    print("-" * 65)

    threads = []
    start_total_time = time.time()

    # Khởi tạo và kích hoạt các threads
    for t_id in range(1, NUM_THREADS + 1):
        t = threading.Thread(target=worker, args=(t_id,))
        threads.append(t)
        t.start()

    # Chờ tất cả threads hoàn thành
    for t in threads:
        t.join()

    total_time_taken = round(time.time() - start_total_time, 2)

    # --- IN BÁO CÁO TỔNG KẾT ---
    print("\n" + "=" * 65)
    print(f"📊 BÁO CÁO KẾT QUẢ TEST LOAD BALANCER (Thời gian: {total_time_taken}s)")
    print("=" * 65)

    total_success = sum(results_counter.values())
    print(f"✅ Thành công: {total_success}/{total_planned_requests} requests")
    
    if total_success > 0:
        print("Tỷ lệ phân bổ tải vào các DB Nodes:")
        for server, count in results_counter.most_common():
            percent = (count / total_success) * 100
            print(f"   👉 Node [ {server:<15} ]: {count:>4} lần ({percent:5.1f}%)")

    if errors_counter:
        total_errors = sum(errors_counter.values())
        print(f"\n❌ Thất bại: {total_errors} requests. Chi tiết lỗi:")
        for err, count in errors_counter.items():
            print(f"   ⚠️ {count} lần bị: {err}")
    else:
        print("\n🎉 Tuyệt vời! 100% request đều kết nối thành công.")


if __name__ == "__main__":
    main()
    