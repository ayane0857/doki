---
layout: ../../layouts/MarkdownLayout.astro
title: コマンドライン（CLI）で実測図を解析する
description: DOSSOK の CLI 版で土器の実測図をバッチ処理するための実行例です。スケールの指定、計算結果の JSON 出力、輪郭の確認画像の保存方法を説明します。
---

CLI 版は GUI を開かずに、画像を解析して結果を出力します。

## 基本

GitHub Releases の Windows インストーラーには GUI 版が入っています。CLI 版は[ソースコード](https://github.com/ayane0857/doki)から使えます。Python 環境でプロジェクトのフォルダーを開き、最初に依存ライブラリをインストールします。

```powershell
python -m pip install -r requirements.txt
python src/pottery_volume.py input.png --scale-mm-per-px 0.5 --debug-dir out
```

[ビルド手順](https://github.com/ayane0857/doki/blob/master/README_BUILD.md)で CLI 版を作成した場合は、PowerShell で次のように実行します。画像のパスは実際の場所に置き換えてください。

```powershell
.\PotteryVolume.exe "C:\data\pottery.png" --scale-mm-per-px 0.13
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

JSON は、指定したときだけ保存されます。入力画像と出力ファイル、または出力ファイル同士のパスが重なると、ファイルを書き込む前に計算が止まります。別のファイル名かフォルダーを指定してください。

## 画像のパスをドラッグで入力する

1. コマンドプロンプトを開き、プロジェクトのフォルダーへ移動します。
2. `python src/pottery_volume.py ` と入力します。**末尾の空白を残して**ください。
3. エクスプローラーから画像ファイルをコマンドプロンプトへドラッグすると、パスが入ります。
4. 必要ならオプションを足して、<kbd>Enter</kbd> を押します。

引数なしで実行すると、設定画面が開きます。
