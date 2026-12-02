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
