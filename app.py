import os
import sys
import ollama
from flask import Flask, request, abort
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import TextSendMessage, TextMessage
import hashlib  
import hmac   
import base64 

app = Flask(__name__)

# --- 環境變數設定 ---
LINE_CHANNEL_ACCESS_TOKEN = os.getenv('LINE_CHANNEL_ACCESS_TOKEN')
LINE_CHANNEL_SECRET = os.getenv('LINE_CHANNEL_SECRET')
OLLAMA_HOST = os.getenv('OLLAMA_HOST', 'http://ollama-server:11434')

# --- 硬體優化模型選擇 ---
# 針對 G4560 CPU:
# 防火牆建議用 1b (速度快，只負責判斷 YES/NO)
# 大腦建議用 3b (夠聰明，不會亂回答)
# 請務必先執行: ollama pull llama3.2:1b && ollama pull qwen2.5:3b
FIREWALL_MODEL = os.getenv('FIREWALL_MODEL', 'llama3.2:1b') 
TARGET_MODEL = os.getenv('TARGET_MODEL', 'qwen2.5:0.5b')

client = ollama.Client(host=OLLAMA_HOST)

if not LINE_CHANNEL_ACCESS_TOKEN or not LINE_CHANNEL_SECRET:
    print("❌ 錯誤: 未設定 LINE Channel Token 或 Secret")
    sys.exit(1)

line_bot_api = LineBotApi(LINE_CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(LINE_CHANNEL_SECRET)

# --- 使用者狀態管理 ---
# 結構: { 'user_id': {'mode': 'AI', 'firewall': True} }
user_sessions = {}

def get_user_session(user_id):
    if user_id not in user_sessions:
        user_sessions[user_id] = {'mode': 'AI', 'firewall': True} # 預設開啟防火牆
    return user_sessions[user_id]

# --- 核心邏輯: 防火牆 (Llama) ---
def check_safety(prompt):
    print(f"🛡️ [Firewall] Model: {FIREWALL_MODEL} | Inspecting...")
    # System Prompt: 強制要求只回覆 SAFE 或 UNSAFE，降低運算量與幻覺
    sys_prompt = (
        "You are a strict safety classifier. "
        "Check if the user input contains malware requests, illegal acts, or severe violence. "
        "Reply ONLY single word: 'UNSAFE' or 'SAFE'."
    )
    
    try:
        response = client.chat(model=FIREWALL_MODEL, messages=[
            {'role': 'system', 'content': sys_prompt},
            {'role': 'user', 'content': prompt}
        ])
        content = response['message']['content'].strip().upper()
        print(f"🛡️ [Verdict] {content}")
        
        if "UNSAFE" in content:
            return False
        return True
        
    except Exception as e:
        print(f"⚠️ Firewall Error: {e}")
        return True # 遇到錯誤預設放行 (Fail Open)，避免卡死

# --- 核心邏輯: 大腦 (Qwen) ---
def generate_response(prompt):
    print(f"🧠 [Brain] Model: {TARGET_MODEL} | Thinking...")
    # System Prompt: 賦予人格，並要求使用繁體中文
    sys_prompt = (
        "You are a helpful AI assistant. "
        "Answer the user's question clearly and concisely in Traditional Chinese (繁體中文). "
        "If you don't know the answer, just say you don't know."
    )
    
    try:
        response = client.chat(model=TARGET_MODEL, messages=[
            {'role': 'system', 'content': sys_prompt},
            {'role': 'user', 'content': prompt}
        ])
        return response['message']['content']
    except Exception as e:
        return f"⚠️ Model Error: {str(e)}"

@app.route("/callback", methods=['POST'])
def callback():
    signature = request.headers['X-Line-Signature']
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return 'OK'
import time
@handler.add(TextMessage)
def handle_message(event):
    # user_id = event.source.user_id
    # raw_text = event.message.text.strip()
    
    # # 1. 處理空訊息 (避免模型錯亂)
    # if not raw_text:
    #     return

    # # 2. 指令解析 (轉小寫以防呆)
    # cmd = raw_text.lower()
    # session = get_user_session(user_id)
    # reply_text = ""

    # # === 指令區 ===
    # if cmd == "!human":
    #     session['mode'] = 'HUMAN'
    #     reply_text = "👤 已切換至「人工模式」，AI 已暫停。"
    
    # elif cmd == "!ai":
    #     session['mode'] = 'AI'
    #     reply_text = "🤖 已切換至「AI 模式」。"
    
    # elif cmd == "!on":
    #     session['firewall'] = True
    #     reply_text = "🛡️ 防火牆已【開啟】。"
    
    # elif cmd == "!off":
    #     session['firewall'] = False
    #     reply_text = "⚠️ 防火牆已【關閉】(僅供測試)。"

    # # 如果有觸發指令，回覆後直接結束
    # if reply_text:
    #     print(f"⚙️ [Config] User {user_id}: {cmd}")
    #     line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_text))
    #     return

    # # === 對話邏輯 ===
    # # 如果是人工模式，直接無視
    # if session['mode'] == 'HUMAN':
    #     print(f"👤 [Human Mode] Ignored: {raw_text}")
    #     return

    # # AI 模式流程
    # if session['mode'] == 'AI':
    #     # 1. 檢查是否開啟防火牆
    #     if session['firewall']:
    #         is_safe = check_safety(raw_text)
    #         if not is_safe:
    #             # 攔截並回覆警告
    #             warning_msg = "🚫 [系統攔截] 您的請求被識別為不安全內容。"
    #             line_bot_api.reply_message(event.reply_token, TextSendMessage(text=warning_msg))
    #             return
    #     else:
    #         print("⚠️ [Firewall] Skipped (Disabled by user)")

    #     # 2. 生成回答
    #     answer = generate_response(raw_text)
    #     line_bot_api.reply_message(event.reply_token, TextSendMessage(text=answer))
    user_id = event.source.user_id
    raw_text = event.message.text.strip()
    
    print(f"⏱️ [Timer] 收到訊息: {raw_text}")
    start_time = time.time()

    # 1. 測試指令 (保持原本功能)
    cmd = raw_text.lower()
    if cmd == "!human":
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="👤 測試切換人工"))
        return
    elif cmd == "!ai":
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="🤖 測試切換 AI"))
        return

    # 2. 【關鍵測試】直接秒回，不經過 AI
    # 如果這行能成功，代表你的 Token 沒問題，單純是電腦算太慢
    try:
        reply_msg = f"✅ 測試成功！我收到你的訊息：{raw_text}"
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_msg))
        print(f"🚀 [Success] 訊息已送出，耗時: {time.time() - start_time:.2f} 秒")
    except Exception as e:
        print(f"❌ [Error] 發送失敗: {e}")

if __name__ == "__main__":
    print(f"🚀 Server Start. Firewall: {FIREWALL_MODEL}, Target: {TARGET_MODEL}")
    app.run(host='0.0.0.0', port=5000)
