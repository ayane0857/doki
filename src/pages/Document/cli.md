---
layout: ../../layouts/MarkdownLayout.astro
title: コマンドラインで使う
description: CLI 版でバッチ処理するための実行例とオプションです。
---

CLI 版は GUI を開かずに、画像を解析して結果を出力します。

## 基本

Windows の配布版は、PowerShell から次のように実行します。画像のパスは実際の場所に置き換えてください。

```powershell
.\PotteryVolume.exe "C:\data\pottery.png" --scale-mm-per-px 0.13
```

ソースから動かす場合は、`PotteryVolume.exe` の代わりに `python src/pottery_volume.py` を使います。

```powershell
python src/pottery_volume.py input.png --scale-mm-per-px 0.5 --debug-dir out
```

> 配布フォルダーでは、`PotteryVolume.exe` と `_internal` フォルダーを同じ場所に置いてください。

オプションの一覧は `--help` で確認できます。

```powershell
.\PotteryVolume.exe --help
```

## スケールの指定

スケールの指定方法は**どれか 1 つ**を選びます。

| 分かっていること | オプション |
| --- | --- |
| 1 px あたりの実寸 | `--scale-mm-per-px 0.13` |
| スケール線の長さ（px）と実寸 | `--scale-bar-px 436 --scale-bar-mm 100` |
| 既知の長さの両端の座標と実寸 | `--scale-points 40,20,140,20 --scale-bar-mm 50` |
| 器高の実寸 | `--vessel-height-mm 120` |

スケールを指定しないと警告が出て、長さは px、体積は px³ で出力されます。

## 結果の保存

| オプション | 保存されるもの |
| --- | --- |
| `--debug-dir DIR` | 検出結果の確認画像（`detection_overlay.png` など） |
| `--json-out path.json` | 解析結果の JSON |

```powershell
.\PotteryVolume.exe "C:\data\pottery.png" --scale-mm-per-px 0.13 --debug-dir ".\debug" --json-out ".\result.json"
```

JSON は、指定したときだけ保存されます。

## 画像のパスをドラッグで入力する

1. コマンドプロンプトを開き、プロジェクトのフォルダーへ移動します。
2. `python src/pottery_volume.py ` と入力します。**末尾の空白を残して**ください。
3. エクスプローラーから画像ファイルをコマンドプロンプトへドラッグすると、パスが入ります。
4. 必要ならオプションを足して、<kbd>Enter</kbd> を押します。

引数なしで実行すると、設定画面が開きます。
