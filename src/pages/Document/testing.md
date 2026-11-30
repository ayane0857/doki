---
layout: ../../layouts/MarkdownLayout.astro
title: テストと品質チェック
description: pytest、Ruff、Pyright の実行方法と、CI の内容です。
---

## 実行する

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
ruff check .
pyright
```

## テストの内容

円筒殻と半球殻の合成線画を処理し、次を確認します。

- 容量と器壁体積が、解析値との誤差 **5% 以内**であること
- スケールの換算が正しいこと

## CI（GitHub Actions）

| 対象 | 内容 |
| --- | --- |
| Ubuntu | Python 3.12・3.13・3.14 でテスト |
| Ubuntu | Python 3.14 で静的解析 |
| Windows | 配布用のビルド |

Pull Request、`master` への push、`v*` タグの push で実行されます。依存関係と対応バージョンは `pyproject.toml` で定義しています。
