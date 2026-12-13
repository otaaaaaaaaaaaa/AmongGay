
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from services.rich_menu_service import create_all_rich_menus


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def main():
    print("リッチメニューを3種類作成します。")
    print("LINE側に新しいメニューが登録されます。")

    try:
        result = create_all_rich_menus()
    except Exception:
        logging.exception("リッチメニュー作成に失敗しました。")
        raise

    print("\n作成完了")
    for menu_type, rich_menu_id in result.items():
        print(f"{menu_type}: {rich_menu_id}")

    print("\n取得したIDはSupabaseのgame_stateに保存されました。")


if __name__ == "__main__":
    main()
