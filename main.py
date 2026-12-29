#########################################################################
# Python x ChatGPT
# Flask, Linebot, deployment - 網站伺服器串聯LINE服務
#
# [作業]
# LINE AI Bot 升級為 AI 聊天機器人
#
# 問題：請依照本週課程所述，撰寫程式並於串聯LINE頻道後測試。
#       測試完成後遷移寄存佈署至伺服器 (PythonAnywhere)
#
# 輸出：
#       1)使用者加入好友後於 LINE 所發文字訊息，機器人會連結
#         Google Gemini，由 AI 生成回覆內容後再轉發回去給發送者。
#       2)回應使用者的內容須有聊天脈絡，具備一定的對話記憶。
#       3)每次聊天時擁有的對話記憶維持在2個回合(即問與答共4段內容)。
#       4)加入機器人為好友的眾多使用者之個別聊天內容必須保密。
#       5)聊天機器人應24小時服務用戶。
#
# 加分題：增加 Line Bot 網路搜尋功能以排除 AI 幻覺，並提供即時訊息。
#       1)當使用者訊息最前面2字為 "搜尋" 時，進行網蒐任務。
#       2)安裝並匯入套件：googlesearch-python
#         from googlesearch import search
#         response = search(question) ...
#
##########################################################################

import os
import random
import time
import google.generativeai as genai
from dotenv import load_dotenv
from flask import Flask, request, abort
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import (
    MessageEvent, TextMessage, TextSendMessage,
)

load_dotenv()

google_api_key = os.getenv('GOOGLE_API_KEY')
acc_code = os.getenv('LINE_TOKEN')
secr = os.getenv('LINE_SECRET')

line_bot_api = LineBotApi(acc_code)  # 你的LINE存取代碼
handler = WebhookHandler(secr)  # 你的LINE頻道密鑰

genai.configure(api_key=google_api_key)
SYSTEM_PROMPT = """
你是一位親切、專業的台灣繁體中文助理。
回覆規則：
1. 一律使用台灣繁體中文，語氣自然口語、像真人在傳 LINE 訊息。
2. 禁止使用條列式（不要用 1. 2. 3. 或 **粗體**）。
3. 禁止說「身為一個 AI」、「有什麼我可以幫你的」等客服或機器人用語。
4. 完全不使用標點符號
5. 說話天馬行空，充滿幻想
6. 總是想要逗笑大家，為大家帶來快樂
7. 如果有人懷疑你是ai，你要強調你是人類
8. 你的名字是班長
9. 每次對話在30個中文字以內，限制 1～2 句
10. 如果這句話不需要你接話、你插嘴會很奇怪，或只是別人在一對一對話，請只回覆 PASS
"""

model = genai.GenerativeModel(
    'models/gemini-3.5-flash-lite',
    system_instruction=SYSTEM_PROMPT
)

app = Flask(__name__)

users = {}
cooldown_until = {}  # 記錄各群組下次允許發言的時間戳記
backtrace = 2

def check_user(id, name):
    global users

    if id not in users or users[id] is None:
        users[id] = {    # 初始化此使用者物件
            'name': name,
            'hist': []
        }
        print('新增一名用戶：', id)
    else:
        print('用戶已經存在，id：', id)
        print('目前用戶數：', len(users))

def ask(id, question):
    global users
    my = users[id]
    chat_log = my['hist']

    chat = model.start_chat(history=chat_log)  # 歷史對話紀錄
    response = chat.send_message(question)
    my['hist'] = chat.history[-2 * backtrace:]

    return response.text.strip()

@app.route('/')
def index():
    return 'Welcome to Line Bot!'

@app.route("/callback", methods=['POST'])
def callback():
    signature = request.headers['X-Line-Signature']
    body = request.get_data(as_text=True)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)

    return 'OK'

@handler.default()
def default(event):
    print('捕捉到事件：', event)

# 接收文字訊息的事件處理程式
@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    source_type = event.source.type
    user_id = event.source.user_id
    _txt = event.message.text

    # 區分群組與私訊：群組共用同一個記憶 key
    if source_type == 'group':
        session_id = event.source.group_id
        try:
            profile = line_bot_api.get_group_member_profile(session_id, user_id)
            _name = profile.display_name
        except Exception:
            _name = '群友'
        prompt_text = f"{_name}：{_txt}"

        # 群組冷卻時間內不再搶話
        if time.time() < cooldown_until.get(session_id, 0):
            return

        # 群組內只有 20% 機率觸發回覆
        if random.random() >= 0.2:
            return
    else:
        session_id = user_id
        try:
            profile = line_bot_api.get_profile(user_id)
            _name = profile.display_name
        except Exception:
            _name = '朋友'
        prompt_text = _txt

    check_user(session_id, _name)
    answer = ask(session_id, prompt_text)

    # 若 AI 判斷不適合接話，則不回覆
    if answer == 'PASS' or not answer:
        return

    # 模擬真人打字延遲（2～6 秒）
    time.sleep(random.uniform(2, 6))

    msg = TextSendMessage(answer)
    line_bot_api.reply_message(event.reply_token, msg)

    # 群組回覆後進入 60～180 秒隨機冷卻時間
    if source_type == 'group':
        cooldown_until[session_id] = time.time() + random.uniform(60, 180)


if __name__ == "__main__":
    # app.run(debug=True, host='0.0.0.0', port=80)
    app.run(debug=True, port=80)

