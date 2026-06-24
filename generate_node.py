import argparse
import os
import sys

from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader

load_dotenv(override=True)

DATA_BASE_PATH = os.getenv("DATA_BASE_PATH")

def generate_node_compose(node_number, port):
    # Lấy thư mục hiện tại của file script để tìm template
    current_dir = os.path.dirname(os.path.abspath(__file__)) if __file__ else "."
    
    # Khởi tạo môi trường Jinja2
    env = Environment(loader=FileSystemLoader(current_dir))
    
    template_file = "docker-compose.node_template.yml"
    output_file = f"docker-compose.node{node_number}.yml"
    
    try:
        # 1. Đọc file template
        template = env.get_template(template_file)
        
        # 2. Đổ dữ liệu (Render) vào các biến {{ NODE_NUMBER }} và {{ PORT }}
        rendered_content = template.render(
            NODE_NUMBER=str(node_number),
            PORT=str(port)
        )
        
        # 3. Ghi nội dung đã sinh ra file docker-compose của node tương ứng
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(rendered_content)
            
        print(f"✅ Thành công: Đã sinh file [{output_file}] với Port [{port}]")
        print(f"👉 Chạy lệnh sau để bật node: docker-compose -f {output_file} up -d\n")
        
    except Exception as e:
        print(f"❌ Thất bại khi sinh file cấu hình: {e}")

if __name__ == "__main__":
    # Khởi tạo Parser nhận tham số từ Command Line
    parser = argparse.ArgumentParser(description="Script để config server mới.")
    parser.add_argument(
        "--nn", 
        type=str, 
        help="Số thứ tự node cần add (VD: 4)",
        default=None
    )
    
    parser.add_argument(
        "--p", 
        type=int, # Để kiểu int vì port là số nguyên
        help="Cổng kết nối của server mới (VD: 14334)",
        default=None
    )
    
    args = parser.parse_args()
    if args.nn==None or args.p==None:
        sys.exit()
        
    node_num = args.nn
    port_num = args.p

    if node_num and port_num:
        folder_path = os.path.join(DATA_BASE_PATH, f"node{node_num}")
        os.makedirs(folder_path, exist_ok=True)
        generate_node_compose(node_num, port_num)
    else:
        print("❌ Lỗi: Thiếu tham số Node Number hoặc Port.")
        