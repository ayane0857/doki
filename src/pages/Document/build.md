---
layout: ../../layouts/MarkdownLayout.astro
title: Windows 版のビルド
description: Setup と GUI を作る手順と、全体の構成です。
---

詳しい手順は、リポジトリの [README_BUILD.md](https://github.com/ayane0857/doki/blob/master/README_BUILD.md) にもあります。

## 構成

```text
PotteryVolume-Setup.exe（Inno Setup、軽量）
  ├─ インストール先・ショートカット・アンインストール
  └─ HTTPS で GUI ZIP を取得 → SHA-256 検証 → staging 展開 → GUI フォルダーを入れ替え

PotteryVolume_gui.exe（PyInstaller onedir）
  └─ 起動後にバックグラウンドで最新版を確認
       └─ 承認後、検証済みの Setup.exe を起動して終了
```

Setup は GUI の ZIP を内包せず、インストール時に GitHub Release から取得します。

## 必要なもの

- Python 3.12〜3.14（CI は 3.14）
- **Inno Setup 6.5.0 以降**（ZIP を扱う `ExtractArchive` が 6.5.0 で追加されたため）

## ビルドする

リポジトリのルートで実行します。

```powershell
python -m pip install -r requirements-dev.txt
cmd.exe /c build\build_exe.bat
.\build\build.ps1
```

| スクリプト                 | 役割                                                                      |
| -------------------------- | ------------------------------------------------------------------------- |
| `build/build_exe.bat`      | ビルド情報を作り、CLI 版と GUI 版を PyInstaller でビルドし、GUI を ZIP 化 |
| `build/prepare_payload.py` | ZIP と SHA-256 のメタデータを作成                                         |
| `build/build.ps1`          | ビルド情報を作り直して `ISCC.exe` で Setup をビルド                       |

### 出力

| 種類           | 場所                                               |
| -------------- | -------------------------------------------------- |
| CLI            | `build/dist/PotteryVolume/PotteryVolume.exe`       |
| GUI フォルダー | `build/dist/PotteryVolume_gui/`                    |
| GUI ZIP        | `build/PotteryVolume-GUI-Windows.zip` と `.sha256` |
| インストーラー | `build/dist/PotteryVolume-Setup.exe`               |

## PyInstaller を直接使う

`.spec` はプロジェクトのルートから実行します。

```powershell
python -m PyInstaller --noconfirm --workpath build/work --distpath build/dist build/PotteryVolume.spec
python -m PyInstaller --noconfirm --workpath build/work --distpath build/dist build/PotteryVolume_gui.spec
```

`PotteryVolume.spec` はコンソール形式の CLI 版、`PotteryVolume_gui.spec` はウィンドウ形式の GUI 版です。GUI 版は RapidOCR と PySide6 のデータ・バイナリ・hidden import を集めます。どちらにも `THIRD_PARTY_LICENSES.txt` を同梱します。

## Linux / macOS

```bash
bash build/build_exe.sh
```

共有ライブラリ付きの Python からビルド用の venv を作って使い、`build/dist/PotteryVolume/` と `build/dist/PotteryVolume_gui/` にアプリフォルダーを作ります。

## ZIP 内のパスの長さを確認する

配布 ZIP（または `PotteryVolume_gui` フォルダー）の最長パスと、展開先の最長パスを確認できます。従来の `MAX_PATH`（260 文字）に収まらないと、終了コード `1` になります。

```powershell
python build\scripts\check_payload_paths.py build\PotteryVolume-GUI-Windows.zip
python build\scripts\check_payload_paths.py build\dist\PotteryVolume_gui --app-dir 'D:\Apps\PotteryVolume'
```
