import io
import logging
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


# =====================================
# ファイル設定
# =====================================

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"

IMAGE_PATHS = {
    "common": ASSETS_DIR / "common.jpeg",
    "crew": ASSETS_DIR / "crew.jpeg",
    "imposter": ASSETS_DIR / "imposter.jpeg",
}

IMAGE_WIDTH = 2500
IMAGE_HEIGHT = 1686

RICH_MENU_SIZE = {
    "width": IMAGE_WIDTH,
    "height": IMAGE_HEIGHT,
}


# =====================================
# 画像処理
# =====================================

def prepare_image(image_path):
    """
    リッチメニュー画像をPNGに変換する。
    """

    image_path = Path(image_path)

    if not image_path.exists():
        raise FileNotFoundError(
            f"画像ファイルが見つかりません: {image_path}"
        )

    with Image.open(image_path) as original:
        image = original.convert("RGB")

        image = image.resize(
            (IMAGE_WIDTH, IMAGE_HEIGHT),
            Image.Resampling.LANCZOS
        )

        output = io.BytesIO()

        image.save(
            output,
            format="PNG",
            optimize=True
        )

        image_bytes = output.getvalue()

    if len(image_bytes) > 1_000_000:
        raise ValueError(
            "リッチメニュー画像が1MBを超えています。"
        )

    return image_bytes


# =====================================
# アクション領域
# =====================================

def _area(
    x,
    y,
    width,
    height,
    action,
    label
):
    """
    リッチメニューのタップ領域を作成する。
    """

    return {
        "bounds": {
            "x": x,
            "y": y,
            "width": width,
            "height": height,
        },
        "action": {
            "type": "postback",
            "data": f"action={action}",
            "displayText": label,
        },
    }


def _three_column_areas(actions):
    """
    3列×2段のリッチメニュー領域を作成する。
    """

    column_width = IMAGE_WIDTH // 3
    row_height = IMAGE_HEIGHT // 2

    areas = []

    for index, (action, label) in enumerate(actions):
        row = index // 3
        column = index % 3

        areas.append(
            _area(
                x=column * column_width,
                y=row * row_height,
                width=(
                    column_width
                    if column < 2
                    else IMAGE_WIDTH - column_width * 2
                ),
                height=(
                    row_height
                    if row == 0
                    else IMAGE_HEIGHT - row_height
                ),
                action=action,
                label=label,
            )
        )

    return areas


# =====================================
# リッチメニュー定義
# =====================================

def build_common_menu():
    """
    共通メニュー。

    上段:
        状況 / 会議 / 投票

    下段:
        設定 / メニュー切り替え / メニュー切り替え
    """

    areas = [
        _area(
            0,
            0,
            IMAGE_WIDTH // 3,
            IMAGE_HEIGHT // 2,
            "status",
            "状況"
        ),
        _area(
            IMAGE_WIDTH // 3,
            0,
            IMAGE_WIDTH // 3,
            IMAGE_HEIGHT // 2,
            "meeting",
            "会議"
        ),
        _area(
            IMAGE_WIDTH * 2 // 3,
            0,
            IMAGE_WIDTH - IMAGE_WIDTH * 2 // 3,
            IMAGE_HEIGHT // 2,
            "meeting",
            "会議"
        ),
        _area(
            0,
            IMAGE_HEIGHT // 2,
            IMAGE_WIDTH // 3,
            IMAGE_HEIGHT - IMAGE_HEIGHT // 2,
            "settings",
            "設定"
        ),
        _area(
            IMAGE_WIDTH // 3,
            IMAGE_HEIGHT // 2,
            IMAGE_WIDTH // 3,
            IMAGE_HEIGHT - IMAGE_HEIGHT // 2,
            "role_menu",
            "メニュー切り替え"
        ),
        _area(
            IMAGE_WIDTH * 2 // 3,
            IMAGE_HEIGHT // 2,
            IMAGE_WIDTH - IMAGE_WIDTH * 2 // 3,
            IMAGE_HEIGHT - IMAGE_HEIGHT // 2,
            "role_menu",
            "メニュー切り替え"
        ),
    ]

    return _build_menu(
        "Among Gay 共通メニュー",
        areas
    )


def build_crew_menu():
    """
    クルー用メニュー。

    上段:
        タスク / 対処完了 / タスク

    下段:
        メインメニューへ
    """

    column_width = IMAGE_WIDTH // 3
    row_height = IMAGE_HEIGHT // 2

    areas = [
        _area(
            0,
            0,
            column_width,
            row_height,
            "task_list",
            "タスク"
        ),
        _area(
            column_width,
            0,
            column_width,
            row_height,
            "resolve_sabotage",
            "対処完了"
        ),
        _area(
            column_width * 2,
            0,
            IMAGE_WIDTH - column_width * 2,
            row_height,
            "task_list",
            "タスク"
        ),
        _area(
            0,
            row_height,
            IMAGE_WIDTH,
            IMAGE_HEIGHT - row_height,
            "common_menu",
            "メインメニューへ"
        ),
    ]

    return _build_menu(
        "Among Gay アナルーメニュー",
        areas
    )


def build_imposter_menu():
    """
    インポスター用メニュー。

    上段:
        殺害 / サボタージュ / タスク

    下段:
        メインメニューへ
    """

    column_width = IMAGE_WIDTH // 3
    row_height = IMAGE_HEIGHT // 2

    areas = [
        _area(
            0,
            0,
            column_width,
            row_height,
            "kill",
            "殺害"
        ),
        _area(
            column_width,
            0,
            column_width,
            row_height,
            "sabotage",
            "サボタージュ"
        ),
        _area(
            column_width * 2,
            0,
            IMAGE_WIDTH - column_width * 2,
            row_height,
            "task_list",
            "タスク"
        ),
        _area(
            0,
            row_height,
            IMAGE_WIDTH,
            IMAGE_HEIGHT - row_height,
            "common_menu",
            "メインメニューへ"
        ),
    ]

    return _build_menu(
        "Among Gay チンポスターメニュー",
        areas
    )


def _build_menu(name, areas):
    """
    LINEリッチメニューのデータを作成する。
    """

    return {
        "size": RICH_MENU_SIZE,
        "selected": True,
        "name": name,
        "chatBarText": "メニュー",
        "areas": areas,
    }


# =====================================
# リッチメニュー作成
# =====================================

def create_menu(menu_type, menu_data):
    """
    リッチメニューを作成して画像を登録する。
    """

    if menu_type not in IMAGE_PATHS:
        raise ValueError(
            f"不明なメニュー種別: {menu_type}"
        )

    image_path = IMAGE_PATHS[menu_type]

    image_bytes = prepare_image(
        image_path
    )

    rich_menu_id = create_rich_menu(
        menu_data
    )

    upload_rich_menu_image(
        rich_menu_id,
        image_bytes
    )

    logger.info(
        "%sメニューを作成しました: %s",
        menu_type,
        rich_menu_id
    )

    return rich_menu_id


def create_all_rich_menus():
    """
    3種類のリッチメニューを作成する。
    """

    menu_ids = get_rich_menu_ids() or {}

    definitions = {
        "common": build_common_menu(),
        "crew": build_crew_menu(),
        "imposter": build_imposter_menu(),
    }

    for menu_type, menu_data in definitions.items():

        existing_id = menu_ids.get(menu_type)

        if existing_id:
            logger.info(
                "%sメニューは登録済みです: %s",
                menu_type,
                existing_id
            )
            continue

        try:
            rich_menu_id = create_menu(
                menu_type,
                menu_data
            )

            menu_ids[menu_type] = rich_menu_id

            save_rich_menu_ids(
                menu_ids
            )

        except Exception:
            logger.exception(
                "%sメニューの作成に失敗しました",
                menu_type
            )
            raise

    return menu_ids


# =====================================
# メニューID取得
# =====================================

def get_menu_id(menu_type):
    """
    メニュー種別からリッチメニューIDを取得する。
    """

    menu_ids = get_rich_menu_ids() or {}

    return menu_ids.get(menu_type)


# =====================================
# ユーザーへの紐付け
# =====================================

def switch_user_menu(user_id, menu_type):
    """
    ユーザーのリッチメニューを切り替える。
    """

    rich_menu_id = get_menu_id(menu_type)

    if not rich_menu_id:
        logger.error(
            "リッチメニューIDがありません: %s",
            menu_type
        )
        return False

    try:
        link_rich_menu(
            str(user_id),
            rich_menu_id
        )

        return True

    except Exception:
        logger.exception(
            "リッチメニュー切り替えに失敗しました"
        )
        return False


def switch_to_common(user_id):
    """
    共通メニューに切り替える。
    """

    return switch_user_menu(
        user_id,
        "common"
    )


def switch_to_role(user_id, role):
    """
    役職に応じたメニューに切り替える。
    """

    if role == "crew":
        menu_type = "crew"

    elif role == "imposter":
        menu_type = "imposter"

    else:
        return switch_to_common(user_id)

    return switch_user_menu(
        user_id,
        menu_type
    )


def unlink_user_menu(user_id):
    """
    ユーザーのリッチメニュー紐付けを解除する。
    """

    try:
        unlink_rich_menu(
            str(user_id)
        )

        return True

    except Exception:
        logger.exception(
            "リッチメニュー解除に失敗しました"
        )
        return False
