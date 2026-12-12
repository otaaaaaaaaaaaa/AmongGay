
from linebot import (
    LineBotApi,
    WebhookHandler,
)

from linebot.models import (
    TextSendMessage,
    FlexSendMessage,
    FlexContainer,
    QuickReply,
    QuickReplyButton,
    MessageAction,
)

from config.settings import (
    CHANNEL_ACCESS_TOKEN,
    CHANNEL_SECRET,
)


# =====================================
# LINE API
# =====================================

line_bot_api = LineBotApi(
    CHANNEL_ACCESS_TOKEN
)

handler = WebhookHandler(
    CHANNEL_SECRET
)


# =====================================
# テキストメッセージ
# =====================================

def reply_text(reply_token, text):
    """返信でテキストを送信する。"""

    line_bot_api.reply_message(
        reply_token,
        TextSendMessage(
            text=str(text)
        )
    )


def push_text(user_id, text):
    """プッシュ通知でテキストを送信する。"""

    line_bot_api.push_message(
        user_id,
        TextSendMessage(
            text=str(text)
        )
    )


# =====================================
# Flex Message
# =====================================

def reply_flex(reply_token, alt_text, contents):
    """返信でFlex Messageを送信する。"""

    flex_contents = FlexContainer.from_json(
        contents
    )

    line_bot_api.reply_message(
        reply_token,
        FlexSendMessage(
            alt_text=str(alt_text),
            contents=flex_contents
        )
    )


def push_flex(user_id, alt_text, contents):
    """プッシュ通知でFlex Messageを送信する。"""

    flex_contents = FlexContainer.from_json(
        contents
    )

    line_bot_api.push_message(
        user_id,
        FlexSendMessage(
            alt_text=str(alt_text),
            contents=flex_contents
        )
    )


# =====================================
# プロフィール取得
# =====================================

def get_profile(user_id):
    """LINEプロフィールを取得する。"""

    try:
        return line_bot_api.get_profile(
            user_id
        )

    except Exception:
        return None


# =====================================
# 旧Quick Reply（移行完了まで互換性維持）
# =====================================

def reply_menu(reply_token):
    """旧メニュー。Flex Message移行後に削除予定。"""

    line_bot_api.reply_message(
        reply_token,
        TextSendMessage(
            text="コマンドを選択してください",
            quick_reply=QuickReply(
                items=[
                    QuickReplyButton(
                        action=MessageAction(
                            label="参加",
                            text="参加"
                        )
                    ),
                    QuickReplyButton(
                        action=MessageAction(
                            label="離脱",
                            text="離脱"
                        )
                    ),
                    QuickReplyButton(
                        action=MessageAction(
                            label="状況",
                            text="状況"
                        )
                    ),
                    QuickReplyButton(
                        action=MessageAction(
                            label="サボタージュ",
                            text="サボタージュ"
                        )
                    ),
                ]
            )
        )
    )
