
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


# =========================================================
# 設定
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"

IMAGE_PATHS = {
    "common": ASSETS_DIR / "common.jpeg",
    "crew": ASSETS_DIR / "crew.jpeg",
    "imposter": ASSETS_DIR / "imposter.jpeg",
}

MENU_WIDTH = 2500
MENU_HEIGHT = 1686

CELL_WIDTH = MENU_WIDTH // 3
CELL_HEIGHT = MENU_HEIGHT // 2


# =========================================================
# 画像処理
# =========================================================

def _prepare_image(image_path):
    """
    Rich Menu用画像を2500×1686のPNGに変換する。
    line_client側のアップロードMIMEタイプに合わせてPNGにする。
    """

    if not image_path.exists():
        raise FileNotFoundError(
            f"Rich Menu画像が見つかりません: {image_path}"
        )

    with Image.open(image_path) as source:
        image = source.convert("RGB")

        image.thumbnail(
            (MENU_WIDTH, MENU_HEIGHT),
            Image.Resampling.LANCZOS,
        )

        canvas = Image.new(
            "RGB",
            (MENU_WIDTH, MENU_HEIGHT),
            "white",
        )

        x = (MENU_WIDTH - image.width) // 2
        y = (MENU_HEIGHT - image.height) // 2

        canvas.paste(image, (x, y))

        output = io.BytesIO()

        canvas.save(
            output,
            format="PNG",
            optimize=True,
        )

        image_bytes = output.getvalue()

    if len(image_bytes) > 1_000_000:
        raise ValueError(
            "Rich Menu画像が1MBを超えています。"
            "画像サイズや画質を調整してください。"
        )

    return image_bytes


# =========================================================
# Rich Menu領域
# =========================================================

def _area(
    x,
    y,
    width,
    height,
    action,
):
    return {
        "bounds": {
            "x": int(x),
            "y": int(y),
            "width": int(width),
            "height": int(height),
        },
        "action": {
            "type": "postback",
            "data": action,
        },
    }


def _cell(column, row):
    return {
        "x": column * CELL_WIDTH,
        "y": row * CELL_HEIGHT,
        "width": CELL_WIDTH,
        "height": CELL_HEIGHT,
    }


def _full_row(row):
    return {
        "x": 0,
        "y": row * CELL_HEIGHT,
        "width": MENU_WIDTH,
        "height": CELL_HEIGHT,
    }


# =========================================================
# メニュー定義
# =========================================================

def _build_common_menu():
    areas = []

    # 上段
    areas.append(
        _area(
            **_cell(0, 0),
            action="action=status",
        )
    )

    areas.append(
        _area(
            **_cell(1, 0),
            action="action=meeting",
        )
    )

    areas.append(
        _area(
            **_cell(2, 0),
            action="action=vote",
        )
    )

    # 下段左: 設定
    areas.append(
        _area(
            **_cell(0, 1),
            action="action=settings",
        )
    )

    # 下段右2箇所: 役職別メニューへの切り替え
    areas.append(
        _area(
            **_cell(1, 1),
            action="action=role_menu",
        )
    )

    areas.append(
        _area(
            **_cell(2, 1),
            action="action=role_menu",
        )
    )

    return areas


def _build_crew_menu():
    areas = []

    # 上段左: タスク
    areas.append(
        _area(
            **_cell(0, 0),
            action="action=task_list",
        )
    )

    # 上段中央: サボタージュ対処
    areas.append(
        _area(
            **_cell(1, 0),
            action="action=resolve_sabotage",
        )
    )

    # 上段右もタスク画面へ
    areas.append(
        _area(
            **_cell(2, 0),
            action="action=task_list",
        )
    )

    # 下段: メインメニューへ
    areas.append(
        _area(
            **_full_row(1),
            action="action=common_menu",
        )
    )

    return areas


def _build_imposter_menu():
    areas = []

    # 上段左: 殺害
    areas.append(
        _area(
            **_cell(0, 0),
            action="action=kill",
        )
    )

    # 上段中央: サボタージュ
    areas.append(
        _area(
            **_cell(1, 0),
            action="action=sabotage",
        )
    )

    # 上段右: タスク
    areas.append(
        _area(
            **_cell(2, 0),
            action="action=task_list",
        )
    )

    # 下段: メインメニューへ
    areas.append(
        _area(
            **_full_row(1),
            action="action=common_menu",
        )
    )

    return areas


MENU_DEFINITIONS = {
    "common": {
        "name": "Among Gay - Main",
        "chatBarText": "メインメニュー",
        "areas": _build_common_menu,
    },
    "crew": {
        "name": "Among Gay - Crew",
        "chatBarText": "クルーメニュー",
        "areas": _build_crew_menu,
    },
    "imposter": {
        "name": "Among Gay - Imposter",
        "chatBarText": "インポスターメニュー",
        "areas": _build_imposter_menu,
    },
}


# =========================================================
# Rich Menu作成
# =========================================================

def _create_one_menu(menu_key):
    definition = MENU_DEFINITIONS[menu_key]

    rich_menu = {
        "size": {
            "width": MENU_WIDTH,
            "height": MENU_HEIGHT,
        },
        "selected": True,
        "name": definition["name"],
        "chatBarText": definition["chatBarText"],
        "areas": definition["areas"](),
    }

    menu_id = create_rich_menu(rich_menu)

    image_bytes = _prepare_image(
        IMAGE_PATHS[menu_key]
    )

    upload_rich_menu_image(
        menu_id,
        image_bytes,
    )

    logger.info(
        "Rich Menu作成完了: %s (%s)",
        menu_key,
        menu_id,
    )

    return menu_id


def create_all_rich_menus():
    """
    未作成のメニューだけを作成する。
    既存IDがあるメニューは再作成しない。
    """

    menu_ids = get_rich_menu_ids() or {}

    changed = False

    for menu_key in MENU_DEFINITIONS:
        if menu_ids.get(menu_key):
            continue

        menu_id = _create_one_menu(menu_key)

        menu_ids[menu_key] = menu_id
        save_rich_menu_ids(menu_ids)

        changed = True

    if changed:
        logger.info("Rich Menu IDをSupabaseに保存しました。")

    return menu_ids


# =========================================================
# メニューID取得
# =========================================================

def get_menu_id(menu_type):
    menu_ids = get_rich_menu_ids()

    menu_id = menu_ids.get(menu_type)

    if not menu_id:
        raise ValueError(
            f"Rich Menuが作成されていません: {menu_type}"
        )

    return menu_id


# =========================================================
# ユーザーへの適用
# =========================================================

def switch_user_menu(user_id, menu_type):
    if menu_type not in MENU_DEFINITIONS:
        raise ValueError(
            f"不明なメニュー種別です: {menu_type}"
        )

    menu_id = get_menu_id(menu_type)

    link_rich_menu(
        str(user_id),
        str(menu_id),
    )

    logger.info(
        "Rich Menu切り替え: user=%s menu=%s",
        user_id,
        menu_type,
    )

    return True


def switch_to_common(user_id):
    return switch_user_menu(
        user_id,
        "common",
    )


def switch_to_role(user_id, role):
    if role == "imposter":
        menu_type = "imposter"
    else:
        menu_type = "crew"

    return switch_user_menu(
        user_id,
        menu_type,
    )


def unlink_user_menu(user_id):
    unlink_rich_menu(str(user_id))
    return True
