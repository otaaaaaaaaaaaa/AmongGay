
import logging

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

logger = logging.getLogger(__name__)


# =====================================
# LINE API
# =====================================

if not CHANNEL_ACCESS_TOKEN:
    raise RuntimeError(
        "環境変数 CHANNEL_ACCESS_TOKEN が設定されていません。"
    )

if not CHANNEL_SECRET:
    raise RuntimeError(
        "環境変数 CHANNEL_SECRET が設定されていません。"
    )

line_bot_api = LineBotApi(CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(CHANNEL_SECRET)


# =====================================
# テキストメッセージ
# =====================================

def reply_text(reply_token, text):
    """返信でテキストを送信する。"""

    line_bot_api.reply_message(
        reply_token,
        TextSendMessage(text=str(text))
    )


def push_text(user_id, text):
    """プッシュ通知でテキストを送信する。"""

    line_bot_api.push_message(
        user_id,
        TextSendMessage(text=str(text))
    )


# =====================================
# Flex Message
# =====================================

def reply_flex(reply_token, alt_text, contents):
    """返信でFlex Messageを送信する。"""

    if isinstance(contents, str):
        flex_contents = FlexContainer.from_json(contents)
    else:
        import json
        flex_contents = FlexContainer.from_json(
            json.dumps(contents, ensure_ascii=False)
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

    if isinstance(contents, str):
        flex_contents = FlexContainer.from_json(contents)
    else:
        import json
        flex_contents = FlexContainer.from_json(
            json.dumps(contents, ensure_ascii=False)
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
        return line_bot_api.get_profile(user_id)

    except Exception:
        logger.exception(
            "LINEプロフィール取得に失敗しました: %s",
            user_id
        )
        return None


# =====================================
# Rich Menu
# =====================================

def create_rich_menu(rich_menu):
    """
    Rich Menuを作成する。

    rich_menuにはlinebot.models.RichMenuを渡す。
    """

    return line_bot_api.create_rich_menu(
        rich_menu=rich_menu
    )


def upload_rich_menu_image(rich_menu_id, image_bytes):
    """Rich MenuにPNG画像をアップロードする。"""

    line_bot_api.set_rich_menu_image(
        rich_menu_id,
        "image/png",
        image_bytes
    )

    logger.info(
        "Rich Menu画像を登録しました: %s",
        rich_menu_id
    )


def link_rich_menu(user_id, rich_menu_id):
    """指定ユーザーにRich Menuを紐付ける。"""

    line_bot_api.link_rich_menu_to_user(
        str(user_id),
        str(rich_menu_id)
    )

    logger.info(
        "Rich Menuをユーザーに紐付けました: user=%s menu=%s",
        user_id,
        rich_menu_id
    )


def unlink_rich_menu(user_id):
    """ユーザーに設定されたRich Menuを解除する。"""

    line_bot_api.unlink_rich_menu_from_user(
        str(user_id)
    )

    logger.info(
        "ユーザーのRich Menu紐付けを解除しました: %s",
        user_id
    )


def set_default_rich_menu(rich_menu_id):
    """デフォルトのRich Menuを設定する。"""

    line_bot_api.set_default_rich_menu(
        str(rich_menu_id)
    )

    logger.info(
        "デフォルトRich Menuを設定しました: %s",
        rich_menu_id
    )


def get_rich_menu(rich_menu_id):
    """Rich Menuの存在・情報を取得する。"""

    return line_bot_api.get_rich_menu(
        str(rich_menu_id)
    )


def delete_rich_menu(rich_menu_id):
    """Rich Menuを削除する。"""

    line_bot_api.delete_rich_menu(
        str(rich_menu_id)
    )

    logger.info(
        "Rich Menuを削除しました: %s",
        rich_menu_id
    )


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
