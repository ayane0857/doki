; DOSSOK GUI installer. The GUI payload is downloaded at install time.

#ifndef AppVersion
  #error AppVersion must be supplied by build.ps1
#endif
#ifndef CommitSha
  #error CommitSha must be supplied by build.ps1
#endif
#ifndef JapaneseLanguageFile
  #error JapaneseLanguageFile must be supplied by build.ps1
#endif

#ifndef PayloadHash
  #error PayloadHash must be supplied by build.ps1
#endif
#ifndef PayloadTag
  #error PayloadTag must be supplied by build.ps1
#endif
#define PayloadBaseUrl "https://github.com/ayane0857/doki/releases/download/" + PayloadTag

[Setup]
AppId={{2D8A1936-4F0A-42D1-9F17-3C67A8F5B2E1}
AppName=DOSSOK
AppVersion={#AppVersion}
AppVerName=DOSSOK {#AppVersion}
AppComments=ビルドコミット: {#CommitSha}
AppPublisher=DOSSOK
AppPublisherURL=https://github.com/ayane0857/doki
AppUpdatesURL=https://github.com/ayane0857/doki/releases
DefaultDirName={localappdata}\Programs\PotteryVolume
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
AppMutex=Local\PotteryVolumeAppMutex
SetupMutex=Local\PotteryVolumeSetupMutex
SetupLogging=yes
UsePreviousAppDir=yes
UninstallDisplayName=DOSSOK
UninstallDisplayIcon={app}\PotteryVolume_gui\DOSSOK.exe
SetupIconFile=..\..\src\doki\gui\doki.ico
OutputDir=..\dist
OutputBaseFilename=PotteryVolume-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchiveExtraction=full

[Languages]
Name: "japanese"; MessagesFile: "{#JapaneseLanguageFile}"

[Tasks]
Name: "desktopicon"; Description: "デスクトップにアイコンを作成する"; GroupDescription: "追加アイコン:"; Flags: checkedonce

[Icons]
Name: "{autoprograms}\DOSSOK"; Filename: "{app}\PotteryVolume_gui\DOSSOK.exe"; WorkingDir: "{app}\PotteryVolume_gui"
Name: "{autodesktop}\DOSSOK"; Filename: "{app}\PotteryVolume_gui\DOSSOK.exe"; WorkingDir: "{app}\PotteryVolume_gui"; Tasks: desktopicon

[Run]
Filename: "{app}\PotteryVolume_gui\DOSSOK.exe"; Description: "インストール後に DOSSOK を起動する"; Flags: postinstall nowait skipifsilent; Check: not IsUpdateMode

[UninstallDelete]
Type: filesandordirs; Name: "{app}\PotteryVolume_gui"
Type: filesandordirs; Name: "{app}\.PotteryVolume-staging"
Type: filesandordirs; Name: "{app}\.PotteryVolume-backup"
Type: dirifempty; Name: "{app}"

[Code]
var
  DownloadPage: TDownloadWizardPage;
  StagingRoot: String;
  PreparedPayload: Boolean;
  UserCancelledDownload: Boolean;
  PayloadReplaced: Boolean;

function IsUpdateMode: Boolean;
begin
  Result := CompareText(ExpandConstant('{param:UPDATE|0}'), '1') = 0;
end;

function OnDownloadProgress(const Url, FileName: String;
  const Progress, ProgressMax: Int64): Boolean;
begin
  Result := Pos('https://', Lowercase(Url)) = 1;
  if not Result then
    Log('Rejected non-HTTPS download URL: ' + Url);
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage(
    'DOSSOK のダウンロード',
    'アプリケーションをダウンロードしています。', @OnDownloadProgress);
  DownloadPage.ShowBaseNameInsteadOfUrl := True;
end;

procedure RemoveTemporaryDownload(const FileName: String);
begin
  if FileExists(FileName) and not DeleteFile(FileName) then
    RaiseException('一時ダウンロードを削除できませんでした: ' + FileName);
end;

procedure SetPayloadStage(var Stage: String; const Name, Detail: String);
begin
  Stage := Name;
  Log('Payload stage: ' + Stage + ' - ' + Detail);
end;

function PayloadError(const Stage, Detail: String): String;
var
  LogPath: String;
begin
  LogPath := ExpandConstant('{log}');
  if LogPath = '' then
    LogPath := ExpandConstant('{%TEMP}');
  Result := 'DOSSOK の準備に失敗しました。' + #13#10 + '工程: ' + Stage;
  if Trim(Detail) <> '' then
    Result := Result + #13#10 + Detail;
  Result := Result + #13#10 + 'Setup ログ: ' + LogPath;
end;

procedure CleanStaging;
begin
  PreparedPayload := False;
  if StagingRoot = '' then
    Exit;
  if DirExists(StagingRoot) and not DelTree(StagingRoot, True, True, True) then
    Log('Could not remove staging directory: ' + StagingRoot)
  else
    StagingRoot := '';
end;

procedure DownloadAndPreparePayload(var Stage: String);
var
  LocalZip: String;
  ExpectedHash: String;
  ZipUrl: String;
  ZipBaseName: String;
  PayloadZip: String;
  NewStagingRoot: String;
  NewGuiDirectory: String;
  BytesDownloaded: Int64;
begin
  ExpectedHash := '{#PayloadHash}';
  ZipUrl := '{#PayloadBaseUrl}/PotteryVolume-GUI-Windows.zip';
  ZipBaseName := 'PotteryVolume-GUI.zip';
  SetPayloadStage(Stage, 'ZIP の取得・SHA-256 検証', ZipUrl);
  PayloadZip := ExpandConstant('{tmp}\' + ZipBaseName);
  RemoveTemporaryDownload(PayloadZip);
  LocalZip := ExpandConstant('{src}\PotteryVolume-GUI-Windows.zip');
  if not IsUpdateMode and FileExists(LocalZip) and
    (CompareText(GetSHA256OfFile(LocalZip), ExpectedHash) = 0) then begin
    SetPayloadStage(Stage, 'ローカル ZIP の検証', LocalZip);
    if not CopyFile(LocalZip, PayloadZip, True) then
      RaiseException('ローカル ZIP を一時フォルダーにコピーできませんでした。');
    if CompareText(GetSHA256OfFile(PayloadZip), ExpectedHash) <> 0 then
      RaiseException('ローカル ZIP の SHA-256 が一致しません。');
    BytesDownloaded := 0;
  end else if WizardSilent then
    BytesDownloaded := DownloadTemporaryFile(ZipUrl, ZipBaseName, ExpectedHash, @OnDownloadProgress)
  else begin
    DownloadPage.Clear;
    DownloadPage.Add(ZipUrl, ZipBaseName, ExpectedHash);
    DownloadPage.Show;
    try
      BytesDownloaded := DownloadPage.Download;
    finally
      UserCancelledDownload := DownloadPage.AbortedByUser;
      DownloadPage.Hide;
    end;
    if UserCancelledDownload then
      RaiseException('ダウンロードがキャンセルされました。');
  end;
  Log('Verified ZIP download bytes: ' + IntToStr(BytesDownloaded));

  NewStagingRoot := ExpandConstant('{app}\.PotteryVolume-staging');
  SetPayloadStage(Stage, 'staging の作成', NewStagingRoot);
  if (StagingRoot <> '') and (CompareText(StagingRoot, NewStagingRoot) <> 0) then
    RaiseException('以前の一時展開先を削除できませんでした: ' + StagingRoot);
  StagingRoot := NewStagingRoot;
  if DirExists(StagingRoot) and not DelTree(StagingRoot, True, True, True) then
    RaiseException('前回の一時ファイルを削除できませんでした。');
  if not ForceDirectories(StagingRoot) then
    RaiseException('一時展開先を作成できませんでした。');
  SetPayloadStage(Stage, 'ZIP の展開', PayloadZip + ' -> ' + StagingRoot);
  ExtractArchive(PayloadZip, StagingRoot, '', True, nil);
  NewGuiDirectory := StagingRoot + '\PotteryVolume_gui';
  SetPayloadStage(Stage, 'EXE の存在確認', NewGuiDirectory + '\DOSSOK.exe');
  if not FileExists(NewGuiDirectory + '\DOSSOK.exe') then
    RaiseException('ZIPにDOSSOK.exeがありません。');
  PreparedPayload := True;
  Log('Payload preparation complete.');
end;

function HasPreparedPayload: Boolean;
begin
  Result := PreparedPayload and
    (CompareText(StagingRoot, ExpandConstant('{app}\.PotteryVolume-staging')) = 0) and
    FileExists(StagingRoot + '\PotteryVolume_gui\DOSSOK.exe');
end;

function PreparePayload: String;
var
  Attempt: Integer;
  RetryChoice: Integer;
  Stage: String;
  ErrorText: String;
begin
  Result := '';
  if HasPreparedPayload then
    Exit;
  CleanStaging;
  repeat
    for Attempt := 1 to 3 do begin
      Stage := '準備の開始';
      UserCancelledDownload := False;
      Log(Format('Payload preparation attempt %d of 3', [Attempt]));
      try
        DownloadAndPreparePayload(Stage);
        Result := '';
        Exit;
      except
        ErrorText := GetExceptionMessage;
        if UserCancelledDownload then
          ErrorText := 'ダウンロードがキャンセルされました。';
        Result := PayloadError(Stage, ErrorText);
        Log('Payload preparation failed: ' + Result);
        CleanStaging;
      end;
      if UserCancelledDownload then
        Exit;
    end;
    RetryChoice := MsgBox(Result + #13#10#13#10 + '準備を再試行しますか？',
      mbError, MB_RETRYCANCEL);
  until RetryChoice <> IDRETRY;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpReady) and not WizardSilent then
    Result := PreparePayload = '';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  NeedsRestart := False;
  Result := '';
  if WizardSilent then
    Result := PreparePayload
  else if not HasPreparedPayload then begin
    Result := PayloadError('EXE の存在確認', '準備済みのアプリケーションがありません。');
    Log(Result);
  end;
end;

procedure DeinitializeSetup;
begin
  CleanStaging;
end;

function SwapPreparedPayload: Boolean;
var
  TargetDirectory: String;
  NewGuiDirectory: String;
  BackupDirectory: String;
  HadOldPayload: Boolean;
begin
  Result := False;
  if not PreparedPayload then
    RaiseException('検証済みのアプリケーションがありません。');
  TargetDirectory := ExpandConstant('{app}\PotteryVolume_gui');
  NewGuiDirectory := StagingRoot + '\PotteryVolume_gui';
  BackupDirectory := ExpandConstant('{app}\.PotteryVolume-backup');
  if DirExists(BackupDirectory) and
    not DelTree(BackupDirectory, True, True, True) then
    RaiseException('前回のバックアップを削除できませんでした。');

  HadOldPayload := DirExists(TargetDirectory);
  if HadOldPayload and not RenameFile(TargetDirectory, BackupDirectory) then
    RaiseException('既存アプリケーションをバックアップできませんでした。');
  if not RenameFile(NewGuiDirectory, TargetDirectory) then begin
    if HadOldPayload and not RenameFile(BackupDirectory, TargetDirectory) then
      RaiseException('新しいアプリケーションを配置できず、既存版の復元にも失敗しました。');
    RaiseException('新しいアプリケーションを配置できませんでした。既存版は復元しました。');
  end;

  if HadOldPayload and not DelTree(BackupDirectory, True, True, True) then
    Log('Could not remove backup directory: ' + BackupDirectory);
  CleanStaging;
  Result := True;
end;

procedure RemoveOldShortcut(const FileName: String);
var
  Shell, Shortcut: Variant;
  OldTarget: String;
begin
  if not FileExists(FileName) then Exit;
  OldTarget := ExpandConstant('{app}\PotteryVolume_gui\PotteryVolume_gui.exe');
  try
    Shell := CreateOleObject('WScript.Shell');
    Shortcut := Shell.CreateShortcut(FileName);
    if (CompareText(Shortcut.TargetPath, OldTarget) = 0) and
       (Shortcut.Arguments = '') then
      if not DeleteFile(FileName) then
        Log('Could not remove old shortcut: ' + FileName);
  except
    Log('Leaving old shortcut in place: ' + GetExceptionMessage);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ErrorCode: Integer;
  ErrorText: String;
  AppDirectory: String;
  AppExecutable: String;
begin
  if CurStep = ssInstall then begin
    PayloadReplaced := False;
    try
      if not SwapPreparedPayload then
        RaiseException('アプリケーションの配置に失敗しました。');
      PayloadReplaced := True;
    except
      ErrorText := GetExceptionMessage;
      Log('Payload replacement failed: ' + ErrorText);
      if SuppressibleMsgBox(
        'DOSSOK の更新に失敗しました。' + #13#10 + ErrorText,
        mbError, MB_OK, IDOK) <> IDOK then
        Log('Unexpected response to payload replacement error.');
      Abort;
    end;
  end;
  if (CurStep = ssDone) and PayloadReplaced then begin
    RemoveOldShortcut(ExpandConstant('{autoprograms}\PotteryVolume.lnk'));
    RemoveOldShortcut(ExpandConstant('{autodesktop}\PotteryVolume.lnk'));
  end;
  if (CurStep = ssDone) and IsUpdateMode and PayloadReplaced then begin
    AppDirectory := ExpandConstant('{app}\PotteryVolume_gui');
    AppExecutable := AppDirectory + '\DOSSOK.exe';
    if FileExists(AppExecutable) then begin
      if not Exec(AppExecutable, '', AppDirectory, SW_SHOWNORMAL,
        ewNoWait, ErrorCode) then
        Log('Could not start the updated GUI. Error code: ' + IntToStr(ErrorCode));
    end;
  end;
end;

procedure RegisterExtraCloseApplicationsResources;
var
  Executable: String;
  Registered: Boolean;
begin
  Executable := ExpandConstant('{app}\PotteryVolume_gui\DOSSOK.exe');
  if not FileExists(Executable) then
    Executable := ExpandConstant('{app}\PotteryVolume_gui\PotteryVolume_gui.exe');
  if FileExists(Executable) then begin
    Registered := RegisterExtraCloseApplicationsResource(False, Executable);
    if not Registered then
      Log('Could not register GUI executable with Restart Manager: ' + Executable);
  end;
end;
