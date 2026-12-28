# DOSSOK Windows版のビルドと公開

## 通常配布版の構成

```text
PotteryVolume-Setup.exe（Inno Setup、軽量）
  ├─ インストール先・ショートカット・アンインストール
  └─ HTTPSでGUI ZIPを取得 → SHA-256検証 → staging展開 → GUIフォルダーを入れ替え

DOSSOK.exe（PyInstaller onedir）
  └─ 起動後にバックグラウンドで最新版を確認
       └─ 承認後、検証済みSetup.exeを起動して終了
```

通常版の更新確認と master の Setup は GitHub Release の `latest` を使います。バージョンタグから作成した Setup は、そのタグの ZIP を取得します。[Microsoft Store 版](#microsoft-store-版のビルドと公開)は同じ GUI フォルダーを MSIX に直接格納します。

0.1.14 からアプリ名を **DOSSOK** に変更しました。GUI は `PotteryVolume_gui\DOSSOK.exe` です。旧版の更新機能からも取得できるよう、Setup・ZIP・署名対象のファイル名、Inno Setup の AppId、既定のインストール先、設定とログの保存先は維持しています。セットアップ完了時に、旧 GUI を直接指す引数なしの標準ショートカットだけを整理します。手動で作成したショートカットやタスクバーのピン留めは必要に応じて新しい EXE に変更してください。

## ビルド要件

- Python 3.12～3.14。CIはPython 3.14を使用します。
- WindowsセットアップのコンパイルにはInno Setup 6.5.0以降が必要です。6.5.0でZIPを扱う `ExtractArchive` と `ArchiveExtraction=full` が追加されました。`DownloadTemporaryFile` のSHA-256検証と `CreateDownloadPage` は6.1以降の機能です。
- Inno Setup 6.5.0以降には公式日本語UI `Languages\Japanese.isl` が同梱されています。見つからない場合は[公式翻訳ページ](https://jrsoftware.org/inno-setup/translations)のJapanese「6.5.0+」を保存し、Inno Setupの `Languages` フォルダーに `Japanese.isl` として置いてください。

## ビルド手順

リポジトリのルートで実行します。

```powershell
python -m pip install -r requirements-dev.txt
cmd.exe /c build\build_exe.bat
.\build\build.ps1
```

`build/build_exe.bat` は `build/BUILD_INFO.json` を生成し、CLI版とGUI版をPyInstallerでビルドして、GUIフォルダーをZIP化します。`build/prepare_payload.py` はZIP内の `PotteryVolume_gui/` 構成を保ち、ZIPとSHA-256メタデータを作成します。`build/build.ps1` は同じビルド情報を再生成してから `ISCC.exe` を実行します。Setup の `AppVersion` と GUI のタイトルに表示する版は、`pyproject.toml` の `project.version` から読みます。リリースタグを作成する前に `project.version` を更新してください。タグ名が `v<project.version>` と一致しないと、タグのビルドは失敗します。コミットは `GITHUB_SHA`、`git rev-parse HEAD`、`dev` の順で決め、GUIに `BUILD_INFO.json` として同梱します。

Setup に同じビルドの ZIP の SHA-256 とダウンロード元のタグを埋め込みます。ZIP を変更したら Setup も作り直してください。出力は次のとおりです。

- CLI: `build/dist\PotteryVolume\PotteryVolume.exe`
- GUIフォルダー: `build/dist\PotteryVolume_gui\`
- 配布用GUI ZIP: `build/PotteryVolume-GUI-Windows.zip` と `.sha256`
- インストーラー: `build/dist\PotteryVolume-Setup.exe`

通常は GitHub Release から GUI ZIP を取得し、Setup に埋め込んだ SHA-256 と照合します。一致しなければインストールを中止します。検証後にインストール先の staging に展開してから `{app}\PotteryVolume_gui` に入れ替えます。入れ替えに失敗したときはバックアップから復元します。

未公開のビルドを試す場合は、ビルド時の `PotteryVolume-GUI-Windows.zip` を Setup と同じフォルダーに置きます。PR 用 Artifact にはこの ZIP を同梱します。手動インストール時のみ、ハッシュが一致するローカル ZIP を優先します。自動更新では常にネットワークから取得します。古い master 版の Setup では `latest` の差し替え後に新しい ZIP を検証できないので、最新の Setup を取得し直してください。

ZIP展開にはInno Setupの `ExtractArchive` を採用しました。6.5.0以降の `ArchiveExtraction=full` はZIPを扱い、公式のセキュリティ説明では外部アーカイブの展開に堅牢なWindowsパス検証を適用して悪意あるパスを防ぐとされています。そのため `tar.exe` / PowerShell展開や独自のZIPパス検査を重ねず、標準の展開処理に任せています。[6.5.0の変更履歴](https://jrsoftware.org/files/is6.5-whatsnew.htm)、[アーカイブ展開](https://jrsoftware.org/inno-setup/documentation/topic_isxfunc_extractarchive.htm)、[セキュリティ対策](https://jrsoftware.org/inno-setup/documentation/topic_securitymeasures.htm)

通常インストールでは「インストール準備完了」画面（`wpReady`）で「インストール」を押すと取得・検証・展開を行います。自動更新では `/SILENT` を検出し、`PrepareToInstall` が進捗ページを開かずに同じ処理を行います。[Inno Setup 公式仕様](https://jrsoftware.org/ishelp/topic_scriptevents.htm)では `/SILENT` でも `NextButtonClick` が呼ばれますが、取得処理は二重に実行しません。失敗すると最大3回試行した後、失敗工程と Setup ログのパスを表示して再試行かキャンセルを選べます。Setup ログの既定の保存先は `%TEMP%` です。

既存GUIの置き換えは取得・検証・staging展開がすべて成功してから行います。更新時はGUIがSetupを `/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /UPDATE=1` 付きで起動し、Inno Setupが前回のインストール先を使います。サイレント時も失敗時の独自エラー・再試行ダイアログは表示します。ZIP取得先の `%TEMP%` と、展開先のインストールドライブには、それぞれダウンロードと展開に必要な空き容量が必要です。ZIP を別途取得するため、Setupの表示容量にはZIPと展開済みGUIのサイズは含まれません。

GUIは `Local\PotteryVolumeAppMutex` という名前付きmutexを保持します。Inno Setupの `AppMutex` が起動時にこのmutexを確認するため、GUI実行中の上書きインストールとアンインストールを検出できます。インストーラー側では `RegisterExtraCloseApplicationsResources` からGUI実行ファイルもRestart Managerへ登録し、Setupのファイル入れ替え時に使用中プロセスを検出します。

### ZIP 展開先のパス長確認

配布用ZIP（またはビルド後の `PotteryVolume_gui` フォルダー）を指定し、最長の相対パスと `{app}\.PotteryVolume-staging` 配下の最長パスを確認できます。`--app-dir` を省略すると、そのWindowsユーザーの既定のインストール先で計測します。従来の `MAX_PATH`（終端のNULを含む260 UTF-16コード単位）に収まらない場合は終了コード `1` になります。

```powershell
python build\scripts\check_payload_paths.py build\PotteryVolume-GUI-Windows.zip
python build\scripts\check_payload_paths.py build\dist\PotteryVolume_gui --app-dir 'D:\Apps\PotteryVolume'
```

## 起動速度（スプラッシュ）の仕組み

- GUI は Qt のスプラッシュだけを表示します。スプラッシュをクリックしても起動は続行します。その後、テーマとメインウィンドウを準備し、ウィンドウ表示の約300ミリ秒後に解析ライブラリーを別スレッドで先読みします。`--batch` は Qt を起動せず、CLI を実行します。
- `python -m pytest -q tests/test_pottery_volume_startup.py` で起動時のクリック、更新確認の反復、操作中に例外が起きた後の継続を検証します。テストは `QT_QPA_PLATFORM=offscreen` で実行し、ネットワークと設定を分離します。
- 起動や操作中に異常終了した場合は通常版の `%LOCALAPPDATA%\PotteryVolume\logs\pottery_volume.log` で起動記録、例外と終了記録を確認します。Store 版の保存先は後述します。復旧可能な操作エラーではエラーコードとログの場所を表示し、操作を続けられるようにします。

## 公開ファイルと更新フロー

GitHub Releaseの公開ルートは `https://github.com/ayane0857/doki/releases/download/latest` です。

```text
PotteryVolume-GUI-Windows.zip
PotteryVolume-GUI-Windows.zip.sha256
PotteryVolume-Setup.exe
PotteryVolume-Setup.exe.sha256
PotteryVolume-Setup.exe.sha256.sigstore.json
```

GUI起動時は8秒のタイムアウトでGitHub APIから `latest` タグのコミットを確認します。新版があれば通知し、「今すぐ更新」「後で」「この版をスキップ」を選べます。スキップしたコミットは `QSettings` に保存されます。オフライン等の自動確認失敗はログに記録し、通知を出しません。「更新を確認…」からの手動確認では最新状態または失敗を表示します。ソース実行と `commit=dev` のビルドでは更新確認を行いません。

「今すぐ更新」を選ぶと、GUI は Setup のチェックサムファイルと [Sigstore](https://docs.sigstore.dev/language_clients/python/) の署名バンドルを取得し、同梱の信頼情報で検証します。署名証明書には GitHub Actions が発行した ID、`ayane0857/doki` の `master` 上の `.github/workflows/build-exe.yml`、利用者が承認したコミットの一致を求めます。検証後に Setup を取得し、SHA-256 が一致した場合だけ起動します。確認中に `latest` が切り替わるなどして検証が失敗した場合は、更新を中止し、改めて「更新を確認…」からやり直してください。

この署名検証は対応版の GUI からの更新時に行います。従来の GUI や、ブラウザーからダウンロードして直接実行する Setup には適用されません。

`PotteryVolume-release.txt` を使う旧版は、この移行後に自動更新を確認できなくなります。旧版をご利用の場合は、[GitHub Releases](https://github.com/ayane0857/doki/releases/download/latest/PotteryVolume-Setup.exe) から最新のSetupを手動でダウンロードして実行してください。

GitHub Actions は上記5ファイルを、`master` のビルドでは `latest`、タグのビルドではそのタグの GitHub Release に公開します。テスト・静的解析・ビルドには `contents: read` を設定し、公開ジョブだけが `contents: write` を使います。署名ジョブだけが `id-token: write` を使い、GitHub Actions の OIDC で署名します。長期の署名鍵をリポジトリに登録する必要はありません。署名の記録は Sigstore の公開透明性ログに残ります。PR では署名・公開を行いません。

## Microsoft Store 版のビルドと公開

| 項目 | 通常配布版 | Microsoft Store 版 |
| --- | --- | --- |
| インストール | Inno Setup が検証済み GUI ZIP を展開 | MSIX に GUI、Python、Qt、DLL、OCR モデルを同梱 |
| 更新 | GitHub Releases、Sigstore によるチェックサムの検証、Setup 起動 | Store が管理。アプリ内の更新確認、通知、設定、Setup 取得・起動は無効 |
| 公開 | GitHub Releases | Partner Center から手動提出 |

どちらも利用者の PC に Python は不要です。Store 版はインストール時に別のアプリ本体を取得しません。Microsoft は[認定後に MSIX に署名](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options)するため、提出用のコード署名証明書、PFX、有料署名サービスは不要です。**未署名 MSIX は提出用です。GitHub Releases に添付したり、そのまま利用者にインストールを案内したりしないでください。**

### 1. アプリ名を予約して識別情報を取得する

1. [Partner Center](https://partner.microsoft.com/dashboard) で Windows アプリの開発者アカウントを登録し、必要な本人確認を済ませます。[公開の手引き](https://learn.microsoft.com/windows/apps/publish/) に沿い、アプリとゲームのダッシュボードから新しい製品を作成し、MSIX の提出フローで `DOSSOK` または利用可能な名前を予約します。
2. 対象アプリの **Product management → Product identity** を開き、[マニフェストに必要な 3 項目](https://learn.microsoft.com/windows/apps/publish/view-app-identity-details)をコピーします。大文字小文字、空白、記号、`CN=` も含めて一致させます。Store ID や Package Family Name は使用しません。

| Partner Center | 環境変数 / GitHub Actions Variables | PowerShell 引数 |
| --- | --- | --- |
| Package/Identity/Name | `MSIX_IDENTITY_NAME` | `-IdentityName` |
| Package/Identity/Publisher | `MSIX_PUBLISHER` | `-Publisher` |
| Package/Properties/PublisherDisplayName | `MSIX_PUBLISHER_DISPLAY_NAME` | `-PublisherDisplayName` |
| 予約済み表示名（既定は `DOSSOK`） | `MSIX_DISPLAY_NAME` | `-DisplayName` |

### 2. Windows で未署名 MSIX を作成する

[Windows SDK](https://developer.microsoft.com/windows/downloads/windows-sdk/) の `MakeAppx.exe` と `MakePri.exe`、通常版と同じ Python 環境を使用します。リポジトリのルートで実行してください。新しい GUI を作る場合は次の手順を実行します。すでに同じソースからビルド済みなら省略できます。

```powershell
cmd.exe /c build\build_exe.bat
if ($LASTEXITCODE -ne 0) { throw "EXE build failed" }
```

`build\build.ps1` や Inno Setup は MSIX 作成には不要です。次の入力欄にそれぞれ実際の値を貼り付けます。環境変数を設定済みなら最終行だけで実行できます。

```powershell
$env:MSIX_IDENTITY_NAME = Read-Host 'Package/Identity/Name'
$env:MSIX_PUBLISHER = Read-Host 'Package/Identity/Publisher'
$env:MSIX_PUBLISHER_DISPLAY_NAME = Read-Host 'Package/Properties/PublisherDisplayName'
$env:MSIX_DISPLAY_NAME = Read-Host 'Reserved name (default DOSSOK)'
.\build\build_msix.ps1
```

`build/dist/PotteryVolume_gui/` の EXE と Python DLL の PE ヘッダーからアーキテクチャを照合します。GUI のビルド情報、DLL、Qt プラグイン、OCR モデルの SHA-256 などを検証し、一時フォルダーに GUI 一式と `LICENSE` をコピーします。既存の `THIRD_PARTY_LICENSES.txt` と GUI のライセンス表示も維持します。

`build/msix/AppxManifest.xml` はテンプレートです。スクリプトが識別情報と版を埋め、`doki.ico` から透過 PNG を各倍率・表示サイズで生成し、[MakePri で画像を索引化](https://learn.microsoft.com/windows/apps/design/iconography/app-icon-construction)します。[MakeAppx](https://learn.microsoft.com/windows/msix/package/create-app-package-with-makeappx-tool) の標準検証に加え、格納した全ファイルの有無とサイズ、CRC、マニフェスト、署名がないことを確認し、次の 2 ファイルを出力します。

```text
build/dist/msix/DOSSOK-0.1.14-x64.msix
build/dist/msix/DOSSOK-0.1.14-x64.msix.sha256
```

**バージョンアップ**時は `pyproject.toml` の `project.version` を上げて EXE から再ビルドします。[Store のバージョン規則](https://learn.microsoft.com/windows/apps/publish/publish-your-app/package-version-numbering?pivots=store-installer-msix)では先頭の 0 は不可、末尾は Store 予約の 0、各項目の上限は 65535 です。0.x から 1.x へ移行しても順序を維持するため、MSIX の Identity だけ `X.Y.Z → (X+1).Y.Z.0` とします。`0.1.13 → 1.1.13.0`、`0.1.14 → 1.1.14.0`、`1.0.0 → 2.0.0.0` となります。GUI 表示、ファイル名、Git タグには元の版を使用します。数値 3 項以外や変換後の範囲外はエラーです。提出済みの版で内容を差し替えず、同じ製品 ID で上位版を提出します。

### 3. GitHub Actions でビルドして取得する

1. リポジトリの **Settings → Secrets and variables → Actions → Variables → New repository variable** で上表の必須 3 項目を登録します。予約名が `DOSSOK` と異なる場合は `MSIX_DISPLAY_NAME` も登録します。秘密鍵や証明書は登録しません。
2. **Actions → Test and Build DOSSOK Setup → Run workflow** でブランチを選びます。手動実行では既定の `artifacts_only` をオンにすると通常版の Release も変更しません。オフにした場合、`master` と `v*` タグでは通常版の署名・公開も実行します。
3. `master` や `v*` タグへの push でも自動実行されます。PR と必須変数の未設定時は `msix` ジョブをスキップします。`msix` は `build` が作成した GUI ZIP を展開し、日本語と空白を含むパスで `--batch` の JSON・グラフ出力を確認した後、PyInstaller を再実行せずに梱包します。通常版の署名・公開はこのジョブに依存しません。
4. 完了した実行の **Summary → Artifacts → DOSSOK-Store-MSIX-unsigned** から 14 日以内にダウンロードします。Artifact の ZIP を展開し、次のように取得した MSIX の SHA-256 を照合します。ファイル名は対象版に合わせてください。

```powershell
$file = '.\DOSSOK-0.1.14-x64.msix'
$hash = (Get-Content -Raw -LiteralPath "$file.sha256").Trim().Split()[0]
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $hash) { throw 'SHA-256 mismatch' }
```

### 4. ローカル専用の自己署名テスト

試験用 Windows VM を推奨します。`-LocalTest` は製品用の環境変数を無視し、テスト専用の `DOSSOK.LocalTest` と `CN=DOSSOK Local Test` を使用します。出力先は `build/dist/msix-local/` です。**テスト用ファイルは提出・配布しません。** 以下は同一 PC での例です。ビルドと署名は通常の PowerShell で行い、公開証明書のインポートと削除だけに管理者権限を使います。証明書を信頼するのは試験機だけとし、秘密鍵はエクスポートしません。

```powershell
$ErrorActionPreference = 'Stop'
.\build\build_msix.ps1 -LocalTest
$dir = Resolve-Path .\build\dist\msix-local
$unsigned = Join-Path $dir 'DOSSOK-0.1.14-x64-local-unsigned.msix'  # 実際の版・アーキテクチャに合わせる
$signed = Join-Path $dir 'DOSSOK-local-signed.msix'
Copy-Item -LiteralPath $unsigned -Destination $signed -Force
# ビルドで表示された SDK ディレクトリに合わせる
$signTool = 'C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\signtool.exe'
$cert = New-SelfSignedCertificate -Type Custom -Subject 'CN=DOSSOK Local Test' `
  -KeyUsage DigitalSignature -KeyExportPolicy NonExportable -HashAlgorithm SHA256 `
  -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}') `
  -CertStoreLocation 'Cert:\CurrentUser\My' -NotAfter (Get-Date).AddDays(7)
$thumb = $cert.Thumbprint
$thumb
& $signTool sign /fd SHA256 /sha1 $thumb $signed
if ($LASTEXITCODE -ne 0) { throw 'SignTool failed' }
$public = Join-Path $dir 'DOSSOK-local.cer'
Export-Certificate -Cert $cert -FilePath $public | Out-Null
```

試験機が別なら、署名した `DOSSOK-local-signed.msix` と公開証明書 `DOSSOK-local.cer` だけをコピーします。試験機の管理者 PowerShell で `$public` に公開証明書の絶対パスを設定し、ビルド機で表示された拇印と照合してからインポートします。

```powershell
$thumb = Read-Host 'Thumbprint from the build PC'
if ((Get-PfxCertificate -FilePath $public).Thumbprint -ne $thumb) { throw 'Certificate mismatch' }
Import-Certificate -FilePath $public -CertStoreLocation 'Cert:\LocalMachine\TrustedPeople' | Out-Null
```

試験ユーザーの通常の PowerShell で署名者の拇印を確認し、Windows の署名検証を通してインストールします。新しいセッションでは `$signed` に署名済みファイルの絶対パス、`$thumb` にビルド機で表示された拇印を設定し直してください。

```powershell
$signature = Get-AuthenticodeSignature -FilePath $signed
if (!$thumb -or $signature.SignerCertificate.Thumbprint -ne $thumb) {
  throw 'Unexpected signer'
}
Add-AppxPackage -Path $signed
```

`/sha1` は署名証明書を選択する拇印です。ファイル署名には `/fd SHA256` を使用します。[証明書の作成](https://learn.microsoft.com/windows/msix/package/create-certificate-package-signing)と [SignTool](https://learn.microsoft.com/windows/msix/package/sign-app-package-using-signtool) も参照してください。試験後、アプリを終了して今回の登録と証明書を削除します。途中で失敗した場合も作成された項目を確認し、この試験の拇印のみを削除してください。

```powershell
# 試験機、インストールしたユーザー
Get-AppxPackage -Name DOSSOK.LocalTest | Remove-AppxPackage
# 試験機、管理者 PowerShell
if ($thumb) { Remove-Item -LiteralPath "Cert:\LocalMachine\TrustedPeople\$thumb" }
# ビルド機、証明書を作成したユーザー
if ($thumb) { Remove-Item -LiteralPath "Cert:\CurrentUser\My\$thumb" -DeleteKey }
```

### 5. インストール後の確認と提出

- Python 未導入の Windows で「DOSSOK (Local Test)」を起動し、オフラインでも解析、目盛り画像の OCR、ライセンス表示ができることを確認します。[GetCurrentPackageFullName](https://learn.microsoft.com/windows/win32/api/appmodel/nf-appmodel-getcurrentpackagefullname) でパッケージ ID を検出するため、自己署名テスト版も Store 版と同じ更新制御になります。展開した EXE の直接起動だけでは判定を確認できません。予期しない API エラー時も安全のためアプリ内更新を停止します。
- 通常版と同時に起動し、Store 版に「更新を確認…」「起動時に更新を確認する」や更新通知がなく、通常版では引き続き利用できることを確認します。テーマ変更後に再起動して各設定を確認します。QSettings のアプリ名とログ用ディレクトリは通常版が `PotteryVolume`、パッケージ版が `PotteryVolumeMSIX` です。通常版のインストーラー用 mutex は共有しません。
- ログは `%LOCALAPPDATA%\PotteryVolumeMSIX\logs`、失敗時は一時フォルダー配下に保存します。Windows による書き込みのリダイレクトにも注意してください。OCR は同梱の検出・分類・認識モデルを検証後に直接読み、メモリ内で再利用します。PyInstaller の Matplotlib フックはプロセスごとの一時領域を使います。
- 日本語と空白を含むユーザーフォルダーから画像を参照し、1 枚・2 枚のドラッグ＆ドロップ、クリップボードへの結果コピー、JSON、デバッグ画像とグラフの保存を確認します。一時出力は指定先の下に作るため、書き込み可能な出力先を指定してください。
- バッチ処理にはパッケージの実行エイリアス `DOSSOK.exe` を使います。GUI 版は標準出力を表示しないため、結果ファイルで確認します。例はリポジトリのルートから実行します。

```powershell
$inputImage = (Resolve-Path .\tests\fixtures\pottery_image.png).Path
$out = Join-Path $env:TEMP 'DOSSOK 動作確認'
$aliasPath = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\DOSSOK.exe'
$arguments = '--batch "{0}" --json-out "{1}\結果.json" --debug-dir "{1}\画像"' -f $inputImage, $out
$proc = Start-Process -FilePath $aliasPath -ArgumentList $arguments -Wait -PassThru
if ($proc.ExitCode -ne 0 -or !(Test-Path "$out\結果.json")) { throw 'Batch failed' }
```

提出時は Partner Center で新しい提出を作成し、[Packages](https://learn.microsoft.com/windows/apps/publish/publish-your-app/upload-app-packages?pivots=store-installer-msix) に **製品 ID でビルドした未署名の `.msix`** をアップロードします。Artifact ZIP、`.sha256`、自己署名版、Setup.exe は提出しません。対象は Windows デスクトップです。価格・提供地域、プロパティ、対象年齢、ストア掲載情報（日本語の説明・画像など）、プライバシー関連の申告を入力します。`runFullTrust` の利用理由には、既存の Win32 / PySide6 アプリがユーザーの選んだ画像をネイティブ DLL と ONNX Runtime でローカル解析し、指定先へ保存することを説明します。[提出前チェックリスト](https://learn.microsoft.com/windows/apps/publish/store-readiness-checklist)を確認して認定へ提出します。CI からの自動公開は行いません。

### トラブルシューティング

| 症状 | 確認すること |
| --- | --- |
| SDK が見つからない | Windows SDK の両ツールが同居するフォルダーを `-SdkBin 'C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64'` などで指定します。Python は `-Python` で指定できます。 |
| GUI、DLL、モデルが不足、または版が不一致 | 固定した `requirements-dev.txt` を用いて EXE から再作成します。RapidOCR を更新する場合は配布元の `default_models.yaml` と `src/doki/scale/bundled_models.py` の対応を検証します。 |
| Artifact がない | PR、必須 Variables、`msix` のログ、保存期間を確認します。Secrets や Environment の変数ではなく Repository variables を使います。 |
| 提出時の識別情報・版エラー | 予約名、3 項目の完全一致、提出済みの最大バージョン、テスト用 ID の混入を確認します。 |
| 署名・インストールに失敗 | テスト版の Publisher と証明書の Subject、期限、試験機の Trusted People、端末ポリシーを確認します。セキュリティ設定を無効化しないでください。 |
| バッチ処理が起動しない | Windows の「アプリ実行エイリアス」で `DOSSOK.exe` を確認し、絶対パスを引用符で囲みます。 |

## 手動テスト

Windows上で確認してください。

1. **クリーンインストール:** Setupを実行し、インストール先選択、スタートメニュー、既定オンのデスクトップアイコン、通常インストール後の起動を確認します。両ショートカットが `PotteryVolume_gui\DOSSOK.exe` を指すことを確認します。
2. **別ドライブ:** `D:\Apps\PotteryVolume` などを選び、ZIPの取得とGUI起動がその場所で成功することを確認します。
3. **サイレント更新:** インストール済み状態からSetupを `/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /UPDATE=1` で起動し、GUIファイルを更新してからGUIが自動起動することを確認します。
4. **オフライン時:** GUIを起動したままネットワークを切断します。起動操作が止まらず、更新確認ダイアログが出ないことを確認します。メニューから手動確認した場合は失敗が表示されることも確認します。
5. **更新中の取得失敗・「インストール準備中」の報告を再確認:** ネットワーク遮断、URL不達、ZIPのみ欠落（テスト用配布先で再現）の各条件でSetupを起動します。「インストール準備完了」から「インストール」を押し、「インストール準備中」に進む場合は「次へ」も押します。ダウンロード失敗時にクラッシュせず、該当する工程名と実在する Setup ログのパスが表示されることを確認します。キャンセル時は以前の `PotteryVolume_gui` が残り、`wpReady` から再実行できることを確認します。接続を戻して再試行し、インストール先を変更した場合も古い staging が使われないことを確認します。サイレント更新でも失敗工程が記録されることを確認します。失敗報告にはエラー全文、`%TEMP%` の Setup ログ、使用した Setup.exe の版を添えてください。
6. **ハッシュ不一致:** テスト用リリースで ZIP または Setup がビルド時のハッシュと一致しない場合に、拒否されること、展開・起動されないこと、既存GUIが残ることを確認します。
7. **GUI起動中の更新:** GUIを複数起動した状態でSetupを開始し、起動時のAppMutex確認で全GUIを手動終了するよう求められることを確認します。すべて閉じて続行し、更新が正常に完了することを確認します。
8. **Restart Manager:** GUIを閉じた状態でSetupを起動し、起動時のAppMutex確認を通過してからインストール開始前にGUIを起動します。続行後、Restart ManagerがGUIを終了して更新することを別に確認します。
9. **アンインストール:** GUI起動中のアンインストールを確認後、終了して再度アンインストールし、`PotteryVolume_gui` と staging / backup に加え、空になったインストール先（既定は `%LOCALAPPDATA%\Programs\PotteryVolume`）が削除されることを確認します。別のテストではインストール先の直下に任意のファイルを置き、アンインストール後もそのファイルとフォルダーが残ることを確認します。親の `Programs` フォルダーは削除しません。
10. **上書きインストール:** 既定のインストール先を変えずにSetupを再実行し、前回のアプリディレクトリとショートカットが維持されて更新されることを確認します。
11. **通知設定:** 「起動時に更新を確認する」をオフにして再起動し自動確認されないこと、再びオンにすると確認されること、スキップしたコミットが自動通知されず手動確認では表示されることを確認します。

## 自動テストと品質チェック

```powershell
python -m pytest -q
python -m ruff check .
python -m pyright
python -m mypy
```
