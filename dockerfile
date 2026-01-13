# 使用輕量級的 Python 3.10 映像檔
FROM python:3.10-slim

# 設定工作目錄
WORKDIR /app

# 複製需求清單並安裝
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 複製主程式
COPY app.py .

# 設定環境變數，確保 Flask 輸出不會被緩衝 (即時看到 Log)
ENV PYTHONUNBUFFERED=1

# 啟動指令
CMD ["python", "app.py"]
