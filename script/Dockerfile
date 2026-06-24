# 1. Khóa cứng ở bản Debian 12 (Bookworm) siêu ổn định
FROM python:3.9-slim-bookworm

# 2. Cập nhật hệ thống và cài đặt các công cụ cần thiết
RUN apt-get update && apt-get install -y \
    curl \
    gnupg \
    unixodbc-dev \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# 3. Thêm GPG key và kho ứng dụng của Microsoft dành riêng cho Debian 12
RUN curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && curl -fsSL https://packages.microsoft.com/config/debian/12/prod.list | tee /etc/apt/sources.list.d/mssql-release.list

# 4. Cài đặt Microsoft ODBC Driver 17
RUN apt-get update \
    && ACCEPT_EULA=Y apt-get install -y msodbcsql17 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 5. Cài đặt thư viện Python (BỔ SUNG THƯ VIỆN SCHEDULE)
# Giữ nguyên 'pyodbc', 'docker', 'python-dotenv' và thêm 'schedule' để hẹn giờ backup
RUN pip install --no-cache-dir pyodbc docker python-dotenv schedule requests

WORKDIR /app

# 6. SỬA ĐỔI: Copy toàn bộ nội dung thư mục ./script vào container (bao gồm cả watcher.py và backup_agent.py)
COPY . .
