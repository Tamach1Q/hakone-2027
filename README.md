# 箱根駅伝2027を20万回開催してみた

## データ収集（Phase 1 / Phase 2）

対象は箱根96〜102回・候補103回、出雲・全日本・予選会2019〜2026年（出雲2020は中止）。
生資料と選手単位のデータは公開リポジトリにコミットしない。サイトの利用条件を確認し、許可された範囲で取得する。

```sh
python -m venv .venv
source .venv/bin/activate
pip install beautifulsoup4 pdfplumber
python collect.py sources
python collect.py build
python collect.py selftest
```

まず sources で確認した資料を data/raw/ 以下に保存する。build は保存済みの資料のみを処理し、取得・解析不足を data/processed/report.json に出力する。欠損を0に変換しない。氏名の異体字は自動統合しない。

2027年候補は正式エントリーではない。過年度の正式エントリーは12月4日より後の情報を含むため、厳密な事前検証には使用基準日の追加確認が必要。

現状: ネットワーク制約のため全件の原資料ダウンロード・実データの一括検証は未完了。スクリプトの対応状況と未実装箇所は docs/sources.md を参照。

## 予測ダッシュボード（ローカルWebアプリ）

シミュレーション結果・起用確率・区間別予測・検証精度・バージョン比較をブラウザで見られる。
ローカルの `outputs/` を読み込む専用アプリ。既定でlocalhostにバインドし、Streamlitの利用統計を無効にする。選手単位データを含むため公開デプロイはしない。

```sh
uv sync --extra app
# 版ごとに出力先を分けて実行すると、自動で一覧に出る（v0.3以前は python -m hakone_lineup）
uv run python -m hakone_model  --profiles data/raw/profiles/2027_updated_v2.csv --output outputs/runs/v0.4/models
uv run python -m hakone_lineup.v04 --profiles data/raw/profiles/2027_updated_v2.csv --output outputs/runs/v0.4/lineup
uv run hakone-app            # http://localhost:8501 が開く
```

画面: 総合予想（優勝・往路・復路・シード確率、順位分布）／チーム別オーダー（選手×区間の起用確率）／
選手の予測タイム（大学ごと・区間ランキング）／モデルの精度／バージョン比較。
`summary.json` を含むフォルダを版として検出する（`outputs/runs/<版>/models`・`outputs/runs/<版>/lineup`）。

既存の v0.4 ZIP は summary.json と CSV を outputs/runs/v0.4/lineup に展開するだけで利用できる。補正内訳から全選手の補正済みタイムを復元するため再シミュレーション不要。v0.3 の ZIP は outputs/runs/v0.3/lineup に置く。区間タイム予測（基礎タイム）とレース用の補正済みタイムは画面で切り替え可能。比較元・比較先ごとに起用モデルを選択する。入力ハッシュが異なる場合は警告を表示する。

新規実行時に入力資料の基準日が確認できていれば `--data-as-of YYYY-MM-DD` を追加する。基準日が不明な既存出力は「未記録」と表示し、生成日時で代用しない。年度別検証は評価チーム数で加重平均し、実オーダー既知の条件付き評価と配置込み評価を区別する。
