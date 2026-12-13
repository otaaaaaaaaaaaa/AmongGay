import os
import logging

from linebot import (
    LineBotApi,
    WebhookHandler,
)

from linebot.models import (
    TextSendMessage,
    FlexSendMessage,
    QuickReply,
    QuickReplyButton,
    MessageAction,
    RichMenu,
)


logger = logging.getLogger(__name__)


# =====================================
# LINE設定
# =====================================

CHANNEL_ACCESS_TOKEN = (
    os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
    or os.getenv("CHANNEL_ACCESS_TOKEN")
)

CHANNEL_SECRET = (
    os.getenv("LINE_CHANNEL_SECRET")
    or os.getenv("CHANNEL_SECRET")
)

if not CHANNEL_ACCESS_TOKEN:
    raise RuntimeError(
        "LINE_CHANNEL_ACCESS_TOKEN が設定されていません。"
    )

if not CHANNEL_SECRET:
    raise RuntimeError(
        "LINE_CHANNEL_SECRET が設定されていません。"
    )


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
    """
    テキストを返信する。
    """

    line_bot_api.reply_message(
        reply_token,
        TextSendMessage(text=str(text))
    )


def push_text(user_id, text):
    """
    ユーザーにテキストを送信する。
    """

    line_bot_api.push_message(
        str(user_id),
        TextSendMessage(text=str(text))
    )


# =====================================
# Flex Message
# =====================================

def _convert_flex_contents(contents):
    """
    Flex Messageの形式を統一する。
    """

    if isinstance(contents, dict):
        # FlexSendMessage形式で渡された場合
        if contents.get("type") == "flex":
            alt_text = contents.get(
                "altText",
                "Among Gay"
            )

            flex_contents = contents.get("contents")

            return alt_text, flex_contents

        # BubbleまたはCarouselが直接渡された場合
        return "Among Gay", contents

    raise TypeError(
        "Flex Messageのcontentsはdictで指定してください。"
    )


def reply_flex(reply_token, contents):
    """
    Flex Messageを返信する。
    """

    alt_text, flex_contents = _convert_flex_contents(
        contents
    )

    message = FlexSendMessage(
        alt_text=alt_text,
        contents=flex_contents
    )

    line_bot_api.reply_message(
        reply_token,
        message
    )


def push_flex(user_id, contents):
    """
    Flex Messageをユーザーに送信する。
    """

    alt_text, flex_contents = _convert_flex_contents(
        contents
    )

    message = FlexSendMessage(
        alt_text=alt_text,
        contents=flex_contents
    )

    line_bot_api.push_message(
        str(user_id),
        message
    )


# =====================================
# プロフィール
# =====================================

def get_profile(user_id):
    """
    LINEプロフィールを取得する。
    """

    return line_bot_api.get_profile(
        str(user_id)
    )


# =====================================
# Quick Reply
# =====================================

def reply_menu(reply_token, items):
    """
    Quick Reply形式のメニューを返信する。

    items:
        ["参加", "離脱", "設定"]
    """

    buttons = []

    for item in items:
        buttons.append(
            QuickReplyButton(
                action=MessageAction(
                    label=str(item)[:20],
                    text=str(item)
                )
            )
        )

    message = TextSendMessage(
        text="メニューを選択してください。",
        quick_reply=QuickReply(
            items=buttons
        )
    )

    line_bot_api.reply_message(
        reply_token,
        message
    )


# =====================================
# リッチメニュー
# =====================================

def create_rich_menu(rich_menu):
    """
    リッチメニューを作成する。

    rich_menu:
        rich_menu_serviceから渡される辞書
    """

    if isinstance(rich_menu, dict):
        rich_menu = RichMenu.new_from_json_dict(
            rich_menu
        )

    rich_menu_id = line_bot_api.create_rich_menu(
        rich_menu
    )

    logger.info(
        "リッチメニューを作成しました: %s",
        rich_menu_id
    )

    return rich_menu_id


def upload_rich_menu_image(
    rich_menu_id,
    image_bytes
):
    """
    リッチメニュー画像をアップロードする。
    """

    line_bot_api.set_rich_menu_image(
        str(rich_menu_id),
        "image/png",
        image_bytes
    )

    logger.info(
        "リッチメニュー画像をアップロードしました: %s",
        rich_menu_id
    )


def link_rich_menu(
    user_id,
    rich_menu_id
):
    """
    ユーザーにリッチメニューを紐付ける。
    """

    line_bot_api.link_rich_menu_to_user(
        str(user_id),
        str(rich_menu_id)
    )

    logger.info(
        "リッチメニューを紐付けました: user=%s menu=%s",
        user_id,
        rich_menu_id
    )


def unlink_rich_menu(user_id):
    """
    ユーザーのリッチメニュー紐付けを解除する。
    """

    line_bot_api.unlink_rich_menu_from_user(
        str(user_id)
    )

    logger.info(
        "リッチメニューの紐付けを解除しました: %s",
        user_id
    )
