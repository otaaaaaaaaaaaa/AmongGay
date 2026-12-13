import io
import logging
import os

from PIL import Image

from config.line_client import (
    create_rich_menu,
    upload_rich_menu_image,
    link_rich_menu,
    unlink_rich_menu,
)

from services.game_state_service import (
    get_rich_menu_ids,
    save_rich_menu_ids,
)

logger = logging.getLogger(__name__)


# =====================================
# 設定
# =====================================

MENU_SIZE = {
    "width": 2500,
    "height": 1686,
}

MENU_FILES = {
    "common": "assets/common.jpeg",
    "crew": "assets/crew.jpeg",
    "imposter": "assets/imposter.jpeg",
}


# =====================================
# 画像処理
# =====================================

def _prepare_image(path):
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"リッチメニュー画像がありません: {path}"
        )

    with Image.open(path) as original:
        image = original.convert("RGB")
        image = image.resize(
            (
                MENU_SIZE["width"],
                MENU_SIZE["height"]
            ),
            Image.Resampling.LANCZOS
        )

        output = io.BytesIO()
        image.save(
            output,
            format="PNG",
            optimize=True
        )

        data = output.getvalue()

    if len(data) > 1_000_000:
        raise ValueError(
            f"画像サイズが1MBを超えています: {path}"
        )

    return data


# =====================================
# エリア定義
# =====================================

def _area(x, y, width, height, action):
    return {
        "bounds": {
            "x": x,
            "y": y,
            "width": width,
            "height": height
        },
        "action": {
            "type": "postback",
            "data": f"action={action}"
        }
    }


def _common_areas():
    """
    共通メニュー

    上段:
      状況 / 会議 / 投票

    下段:
      設定 / メニュー切り替え / メニュー切り替え
    """

    cell_w = 2500 // 3
    top_h = 843

    return [
        _area(
            0, 0,
            cell_w, top_h,
            "status"
        ),
        _area(
            cell_w, 0,
            cell_w, top_h,
            "meeting"
        ),
        _area(
            cell_w * 2, 0,
            2500 - cell_w * 2,
            top_h,
            "vote"
        ),
        _area(
            0, top_h,
            cell_w, 843,
            "settings"
        ),
        _area(
            cell_w, top_h,
            cell_w, 843,
            "role_menu"
        ),
        _area(
            cell_w * 2, top_h,
            2500 - cell_w * 2,
            843,
            "role_menu"
        ),
    ]


def _crew_areas():
    """
    クルー専用メニュー

    上段:
      タスク / 対処完了 / タスク

    下段:
      メインメニューへ
    """

    cell_w = 2500 // 3
    top_h = 843

    return [
        _area(
            0, 0,
            cell_w, top_h,
            "task_list"
        ),
        _area(
            cell_w, 0,
            cell_w, top_h,
            "resolve_sabotage"
        ),
        _area(
            cell_w * 2, 0,
            2500 - cell_w * 2,
            top_h,
            "task_list"
        ),
        _area(
            0, top_h,
            2500, 843,
            "common_menu"
        ),
    ]


def _imposter_areas():
    """
    インポスター専用メニュー

    上段:
      殺害 / サボタージュ / タスク

    下段:
      メインメニューへ
    """

    cell_w = 2500 // 3
    top_h = 843

    return [
        _area(
            0, 0,
            cell_w, top_h,
            "kill"
        ),
        _area(
            cell_w, 0,
            cell_w, top_h,
            "sabotage"
        ),
        _area(
            cell_w * 2, 0,
            2500 - cell_w * 2,
            top_h,
            "task_list"
        ),
        _area(
            0, top_h,
            2500, 843,
            "common_menu"
        ),
    ]


# =====================================
# リッチメニュー定義
# =====================================

def _build_menu(name, areas):
    return {
        "size": MENU_SIZE,
        "selected": True,
        "name": name,
        "chatBarText": "メニュー",
        "areas": areas
    }


MENU_DEFINITIONS = {
    "common": _build_menu(
        "Among Gay メインメニュー",
        _common_areas()
    ),
    "crew": _build_menu(
        "Among Gay クルーメニュー",
        _crew_areas()
    ),
    "imposter": _build_menu(
        "Among Gay インポスターメニュー",
        _imposter_areas()
    ),
}


# =====================================
# メニュー作成
# =====================================

def create_menu(menu_type):
    if menu_type not in MENU_DEFINITIONS:
        raise ValueError(
            f"不明なメニュータイプ: {menu_type}"
        )

    definition = MENU_DEFINITIONS[menu_type]
    image_path = MENU_FILES[menu_type]

    menu_id = create_rich_menu(definition)

    if not menu_id:
        raise RuntimeError(
            f"{menu_type} のリッチメニュー作成に失敗しました"
        )

    image_data = _prepare_image(image_path)

    upload_rich_menu_image(
        menu_id,
        image_data
    )

    return menu_id


def create_all_rich_menus():
    """
    未作成のメニューだけ作成する。
    既存IDがある場合は再利用する。
    """

    menu_ids = get_rich_menu_ids()

    for menu_type in MENU_DEFINITIONS:
        if menu_ids.get(menu_type):
            continue

        logger.info(
            "リッチメニューを作成します: %s",
            menu_type
        )

        menu_ids[menu_type] = create_menu(
            menu_type
        )

    save_rich_menu_ids(menu_ids)

    return menu_ids


# =====================================
# メニューID取得
# =====================================

def get_menu_id(menu_type):
    menu_ids = get_rich_menu_ids()

    menu_id = menu_ids.get(menu_type)

    if not menu_id:
        raise RuntimeError(
            f"リッチメニューが未作成です: {menu_type}"
        )

    return menu_id


# =====================================
# ユーザーのメニュー切り替え
# =====================================

def switch_user_menu(user_id, menu_type):
    menu_id = get_menu_id(menu_type)

    return link_rich_menu(
        str(user_id),
        menu_id
    )


def switch_to_common(user_id):
    return switch_user_menu(
        user_id,
        "common"
    )


def switch_to_role(user_id, role):
    if role == "crew":
        menu_type = "crew"

    elif role == "imposter":
        menu_type = "imposter"

    else:
        raise ValueError(
            f"不明な役職です: {role}"
        )

    return switch_user_menu(
        user_id,
        menu_type
    )


def unlink_user_menu(user_id):
    return unlink_rich_menu(
        str(user_id)
    )
