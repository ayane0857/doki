---
layout: ../../layouts/MarkdownLayout.astro
title: リリースと更新
description: バージョン付きリリースの手順と、自動更新の仕組みです。
---

## 自動で行われること

| きっかけ | 動作 |
| --- | --- |
| Pull Request / `master` への push | テストと静的解析。Windows 用 Setup を `PotteryVolume-Setup` Artifact として保存 |
| `master` への push | 更新用の rolling Release `latest` を更新 |
| `v*` タグの push | タグ名の GitHub Release に Setup・GUI ZIP・SHA-256 を添付 |

## バージョン付きリリースの手順

`pyproject.toml` の `project.version` とタグ名を一致させます。

> タグ名が `v<project.version>` と一致しないと、タグのビルドは失敗します。

たとえば `0.1.7` を出すときは、次の順に進めます。

```powershell
# 1. pyproject.toml の project.version を 0.1.7 に変更してからコミット
git add pyproject.toml
git commit -m "Bump version to 0.1.7"
git push origin master

# 2. push したコミットにタグを付けて公開
git tag -a v0.1.7 -m "Release v0.1.7"
git push origin v0.1.7
```

タグの push で、GitHub Actions がテスト・静的解析・Windows ビルドを実行します。成功すると `v0.1.7` の Release が作られ、Setup、GUI ZIP、各 SHA-256 ファイルが添付されます。結果は Actions と GitHub Releases で確認してください。現在の Workflow は、タグ付き Release をプレリリースとして作成します。

## 公開ファイルと更新の流れ

公開先は `https://github.com/ayane0857/doki/releases/download/latest` です。

```text
PotteryVolume-GUI-Windows.zip
PotteryVolume-GUI-Windows.zip.sha256
PotteryVolume-Setup.exe
PotteryVolume-Setup.exe.sha256
```

1. GUI は起動時に、8 秒のタイムアウトで GitHub API から `latest` タグのコミットを確認します。
2. 新しい版があれば通知し、「今すぐ更新」「後で」「この版をスキップ」を選べます。スキップしたコミットは保存されます。
3. 更新するときは、Setup を取得して `latest` の `.sha256` と照合してから起動します。

オフラインなどで自動確認に失敗しても、ログに残すだけで通知は出ません。「更新を確認…」からの手動確認では、最新状態か失敗かが表示されます。ソースから実行した場合と、`commit=dev` のビルドでは、更新確認を行いません。
