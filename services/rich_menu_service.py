
import io
import logging
import os
from pathlib import Path

from PIL import Image

from config.line_client import (
    create_rich_menu,
    upload_rich_menu_image,
    link_rich_menu,
    unlink_rich_menu,
)
from services.game_state_service import (
    save_rich_menu_ids,
    get_rich_menu_ids,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

IMAGE_PATHS = {
    "common": PROJECT_ROOT / "assets" / "common.jpeg",
    "crew": PROJECT_ROOT / "assets" / "crew.jpeg",
    "imposter": PROJECT_ROOT / "assets" / "imposter.jpeg",
}

MENU_WIDTH = 2500
MENU_HEIGHT = 1686


def _prepare_image(path):
    """
    LINE用に2500x1686へ変換する。
    元画像は切り取らず、白背景に収める。
    """
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"リッチメニュー画像がありません: {path}")

    with Image.open(path) as source:
        image = source.convert("RGB")
        image.thumbnail((MENU_WIDTH, MENU_HEIGHT), Image.Resampling.LANCZOS)

        canvas = Image.new(
            "RGB",
            (MENU_WIDTH, MENU_HEIGHT),
            "white",
        )

        x = (MENU_WIDTH - image.width) // 2
        y = (MENU_HEIGHT - image.height) // 2
        canvas.paste(image, (x, y))

        output = io.BytesIO()
        canvas.save(output, format="JPEG", quality=92, optimize=True)
        data = output.getvalue()

    if len(data) > 1_000_000:
        output = io.BytesIO()
        canvas.save(output, format="JPEG", quality=82, optimize=True)
        data = output.getvalue()

    if len(data) > 1_000_000:
        raise ValueError("変換後のリッチメニュー画像が1MBを超えています。")

    return data


def _area(x, y, width, height, label, data):
    return {
        "bounds": {
            "x": x,
            "y": y,
            "width": width,
            "height": height,
        },
        "action": {
            "type": "postback",
            "label": label,
            "data": data,
            "displayText": label,
        },
    }


def _common_areas():
    """
    共通メニュー:
    上段: 状況 / 会議 / 投票
    下段: 設定 / メニュー切り替え（右2枠）
    """
    x0 = 125
    content_width = 2250
    col = content_width // 3
    half_height = MENU_HEIGHT // 2

    return [
        _area(x0, 0, col, half_height, "状況", "action=status"),
        _area(x0 + col, 0, col, half_height, "会議", "action=meeting"),
        _area(x0 + col * 2, 0, content_width - col * 2, half_height, "投票", "action=vote"),
        _area(x0, half_height, col, half_height, "設定", "action=settings"),
        _area(x0 + col, half_height, content_width - col, half_height, "メニュー切り替え", "action=role_menu"),
    ]


def _crew_areas():
    x0 = 125
    content_width = 2250
    col = content_width // 3

    return [
        _area(x0, 0, col, MENU_HEIGHT, "タスク", "action=task_list"),
        _area(x0 + col, 0, col, MENU_HEIGHT, "対処完了", "action=resolve_sabotage"),
        _area(x0 + col * 2, 0, content_width - col * 2, MENU_HEIGHT, "メインメニューへ", "action=common_menu"),
    ]


def _imposter_areas():
    x0 = 125
    content_width = 2250
    col = content_width // 2
    half_height = MENU_HEIGHT // 2

    return [
        _area(x0, 0, col, half_height, "殺害", "action=kill"),
        _area(x0 + col, 0, content_width - col, half_height, "サボタージュ", "action=sabotage"),
        _area(x0, half_height, col, half_height, "タスク", "action=task_list"),
        _area(x0 + col, half_height, content_width - col, half_height, "メインメニューへ", "action=common_menu"),
    ]


MENU_DEFINITIONS = {
    "common": {
        "name": "AmongGay_Common",
        "chatBarText": "メインメニュー",
        "areas": _common_areas,
    },
    "crew": {
        "name": "AmongGay_Crew",
        "chatBarText": "アナルーメニュー",
        "areas": _crew_areas,
    },
    "imposter": {
        "name": "AmongGay_Imposter",
        "chatBarText": "チンポスターメニュー",
        "areas": _imposter_areas,
    },
}


def create_all_rich_menus():
    """
    3種類のリッチメニューを新規作成する。
    既存メニューは削除しない。
    """
    created = {}

    for key, definition in MENU_DEFINITIONS.items():
        image_path = IMAGE_PATHS[key]
        image_data = _prepare_image(image_path)

        rich_menu = {
            "size": {
                "width": MENU_WIDTH,
                "height": MENU_HEIGHT,
            },
            "selected": False,
            "name": definition["name"],
            "chatBarText": definition["chatBarText"],
            "areas": definition["areas"](),
        }

        rich_menu_id = create_rich_menu(rich_menu)

        if not rich_menu_id:
            raise RuntimeError(f"{key} のリッチメニューIDを取得できませんでした。")

        upload_rich_menu_image(rich_menu_id, image_data)
        created[key] = rich_menu_id

        logger.info("リッチメニュー作成完了: %s", key)

    save_rich_menu_ids(
        created["common"],
        created["crew"],
        created["imposter"],
    )

    return created


def get_menu_id(menu_type):
    ids = get_rich_menu_ids()
    return ids.get(menu_type)


def switch_user_menu(user_id, menu_type):
    """
    指定ユーザーのリッチメニューを切り替える。
    menu_type: common / crew / imposter
    """
    if menu_type not in ("common", "crew", "imposter"):
        raise ValueError("不正なメニュー種別です。")

    rich_menu_id = get_menu_id(menu_type)

    if not rich_menu_id:
        raise RuntimeError(
            "リッチメニューIDが登録されていません。"
            "先に setup_rich_menus.py を実行してください。"
        )

    link_rich_menu(str(user_id), rich_menu_id)
    return rich_menu_id


def switch_to_common(user_id):
    return switch_user_menu(user_id, "common")


def switch_to_role(user_id, role):
    if role == "imposter":
        return switch_user_menu(user_id, "imposter")

    return switch_user_menu(user_id, "crew")


def unlink_user_menu(user_id):
    unlink_rich_menu(str(user_id))
