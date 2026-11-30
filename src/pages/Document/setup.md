---
layout: ../../layouts/MarkdownLayout.astro
title: Python 環境のセットアップ
description: ソースコードから動かす、または開発するときの準備です。
---

Windows 版の Setup を使う場合、この手順は不要です。ソースから動かす、または開発に参加するときに読んでください。

## 動作環境

- Python **3.12 以上 3.15 未満**（Windows x64 の CPython 3.14 で動作確認）
- GUI は PySide6 を使います

## インストール

```powershell
python -m pip install -r requirements.txt
```

> PySide6 の Qt ランタイムも含まれます。GUI を使うときは、必ずこのコマンドを実行してください。

テストや EXE の作成に使う開発ツールも入れる場合は、こちらです。

```powershell
python -m pip install -r requirements-dev.txt
```

## 起動する

```powershell
python src/pottery_volume_gui.pyw
```

## 主なライブラリ

バージョンは固定されています。

| ライブラリ | バージョン | 用途 |
| --- | --- | --- |
| NumPy | 2.5.4 | 数値計算 |
| OpenCV (headless) | 5.0.0.93 | 画像処理 |
| scikit-image | 0.26.0 | 画像処理 |
| SciPy | 1.18.1 | 平滑化・補間 |
| Matplotlib | 3.11.2 | デバッグ画像 |
| RapidOCR / ONNX Runtime | 3.10.0 / 1.31.1 | 目盛りの OCR |
| PySide6 | 6.10.1 | GUI |
