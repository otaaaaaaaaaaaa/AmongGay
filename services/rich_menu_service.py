
import io
import logging
from pathlib import Path

from PIL import Image

from linebot.models import (
    RichMenu,
    RichMenuSize,
    RichMenuArea,
    RichMenuBounds,
    PostbackAction,
)

from config.line_client import (
    create_rich_menu,
    upload_rich_menu_image,
    link_rich_menu,
    delete_rich_menu,
)

from services.game_state_service import (
    save_rich_menu_ids,
    get_rich_menu_ids,
)

logger = logging.getLogger(__name__)

# =====================================
# 基本設定
# =====================================

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"

# 元画像の比率を保ちつつ、LINEの上限内に収める
MENU_WIDTH = 2248
MENU_HEIGHT = 1686

IMAGE_FILES = {
    "common": ASSETS_DIR / "common.jpeg",
    "crew": ASSETS_DIR / "crew.jpeg",
    "imposter": ASSETS_DIR / "imposter.jpeg",
}


# =====================================
# 画像処理
# =====================================

def _prepare_image(image_path):
    if not image_path.exists():
        raise FileNotFoundError(
            f"リッチメニュー画像がありません: {image_path}"
        )

    with Image.open(image_path) as original:
        image = original.convert("RGB")

        # 画像全体を表示する。切り抜きはしない。
        image = image.resize(
            (MENU_WIDTH, MENU_HEIGHT),
            Image.Resampling.LANCZOS
        )

        output = io.BytesIO()

        image.save(
            output,
            format="JPEG",
            quality=88,
            optimize=True
        )

        image_bytes = output.getvalue()

    if len(image_bytes) > 1_000_000:
        raise ValueError(
            f"画像サイズが1MBを超えています: {image_path.name}"
        )

    return image_bytes


# =====================================
# タップ領域
# =====================================

def _area(x, y, width, height, action, label):
    return RichMenuArea(
        bounds=RichMenuBounds(
            x=int(x),
            y=int(y),
            width=int(width),
            height=int(height)
        ),
        action=PostbackAction(
            data=f"action={action}",
            display_text=label
        )
    )


def _common_areas():
    """
    共通メニュー画像

    上段:
      ゲーム状況 / 会議 / 投票

    下段:
      設定 / 役職メニューへ
    """

    top_y = 180
    top_height = 360
    top_width = MENU_WIDTH // 3

    bottom_y = 1120
    bottom_height = 460

    return [
        _area(
            0, top_y,
            top_width, top_height,
            "status", "ゲーム状況"
        ),
        _area(
            top_width, top_y,
            top_width, top_height,
            "meeting", "会議"
        ),
        _area(
            top_width * 2, top_y,
            MENU_WIDTH - top_width * 2, top_height,
            "vote", "投票"
        ),
        _area(
            0, bottom_y,
            850, bottom_height,
            "settings", "設定"
        ),
        _area(
            850, bottom_y,
            MENU_WIDTH - 850, bottom_height,
            "switch_menu", "役職メニューへ"
        ),
    ]


def _crew_areas():
    """
    アナルーメニュー画像

    上段:
      タスク / 対処完了 / メインメニューへ
    """

    top_y = 300
    top_height = 520
    column_width = MENU_WIDTH // 3

    return [
        _area(
            0, top_y,
            column_width, top_height,
            "tasks", "タスク"
        ),
        _area(
            column_width, top_y,
            column_width, top_height,
            "resolve_sabotage", "対処完了"
        ),
        _area(
            column_width * 2, top_y,
            MENU_WIDTH - column_width * 2, top_height,
            "main_menu", "メインメニューへ"
        ),
    ]


def _imposter_areas():
    """
    チンポスターメニュー画像

    上段:
      殺害 / サボタージュ

    下段:
      タスク / メインメニューへ
    """

    half_width = MENU_WIDTH // 2

    return [
        _area(
            0, 120,
            half_width, 430,
            "kill", "殺害"
        ),
        _area(
            half_width, 120,
            MENU_WIDTH - half_width, 430,
            "sabotage", "サボタージュ"
        ),
        _area(
            0, 1130,
            half_width, 450,
            "tasks", "タスク"
        ),
        _area(
            half_width, 1130,
            MENU_WIDTH - half_width, 450,
            "main_menu", "メインメニューへ"
        ),
    ]


# =====================================
# リッチメニュー定義
# =====================================

def _build_rich_menu(name, areas):
    return RichMenu(
        size=RichMenuSize(
            width=MENU_WIDTH,
            height=MENU_HEIGHT
        ),
        selected=True,
        name=name,
        chat_bar_text=name,
        areas=areas
    )


# =====================================
# 1種類のメニューを作成
# =====================================

def _create_one_menu(name, image_path, areas):
    image_bytes = _prepare_image(image_path)

    rich_menu = _build_rich_menu(
        name,
        areas
    )

    rich_menu_id = create_rich_menu(rich_menu)

    if not rich_menu_id:
        raise RuntimeError(
            f"{name} のリッチメニューIDを取得できませんでした"
        )

    try:
        upload_rich_menu_image(
            rich_menu_id,
            image_bytes
        )

    except Exception:
        logger.exception(
            "画像アップロード失敗: %s",
            name
        )

        try:
            delete_rich_menu(rich_menu_id)
        except Exception:
            logger.exception(
                "作成途中のメニュー削除に失敗しました"
            )

        raise

    logger.info(
        "リッチメニュー作成完了: %s (%s)",
        name,
        rich_menu_id
    )

    return rich_menu_id


# =====================================
# 3種類まとめて作成
# =====================================

def create_all_rich_menus(force=False):
    old_ids = get_rich_menu_ids()

    if (
        not force
        and all(
            old_ids.get(key)
            for key in ("common", "crew", "imposter")
        )
    ):
        logger.info(
            "リッチメニューはすでに登録されています"
        )

        return old_ids

    created_ids = {}

    definitions = [
        (
            "common",
            "Among Gay 共通",
            IMAGE_FILES["common"],
            _common_areas()
        ),
        (
            "crew",
            "Among Gay アナルー",
            IMAGE_FILES["crew"],
            _crew_areas()
        ),
        (
            "imposter",
            "Among Gay チンポスター",
            IMAGE_FILES["imposter"],
            _imposter_areas()
        ),
    ]

    try:
        for key, name, image_path, areas in definitions:
            created_ids[key] = _create_one_menu(
                name,
                image_path,
                areas
            )

        # 3種類すべて作成できてからIDを保存
        save_rich_menu_ids(
            created_ids["common"],
            created_ids["crew"],
            created_ids["imposter"]
        )

        # 新しいメニューの作成後に古いものを削除
        for old_id in old_ids.values():
            if (
                old_id
                and old_id not in created_ids.values()
            ):
                try:
                    delete_rich_menu(old_id)
                except Exception:
                    logger.exception(
                        "古いリッチメニュー削除失敗: %s",
                        old_id
                    )

        logger.info(
            "3種類のリッチメニューを登録しました"
        )

        return created_ids

    except Exception:
        logger.exception(
            "リッチメニュー作成処理に失敗しました"
        )

        for rich_menu_id in created_ids.values():
            try:
                delete_rich_menu(rich_menu_id)
            except Exception:
                logger.exception(
                    "作成途中のメニュー削除失敗: %s",
                    rich_menu_id
                )

        raise


# =====================================
# ユーザーごとのメニュー切り替え
# =====================================

def _switch_menu(user_id, menu_type):
    ids = get_rich_menu_ids()

    rich_menu_id = ids.get(menu_type)

    if not rich_menu_id:
        logger.error(
            "リッチメニューIDが未登録です: %s",
            menu_type
        )
        return False

    link_rich_menu(
        str(user_id),
        rich_menu_id
    )

    return True


def switch_to_common_menu(user_id):
    return _switch_menu(user_id, "common")


def switch_to_crew_menu(user_id):
    return _switch_menu(user_id, "crew")


def switch_to_imposter_menu(user_id):
    return _switch_menu(user_id, "imposter")
