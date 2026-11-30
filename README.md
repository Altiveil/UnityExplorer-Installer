# Altiveil · UnityExplorer Installer

[![Latest release](https://img.shields.io/github/v/release/Altiveil/UnityExplorer-Installer?style=flat-square&label=release&color=477A62)](https://github.com/Altiveil/UnityExplorer-Installer/releases/latest)
[![Windows build](https://img.shields.io/github/actions/workflow/status/Altiveil/UnityExplorer-Installer/windows.yml?branch=main&style=flat-square&label=build&logo=github)](https://github.com/Altiveil/UnityExplorer-Installer/actions/workflows/windows.yml)
[![Platform: Windows x64](https://img.shields.io/badge/platform-Windows%20x64-3876AB?style=flat-square)](#動作環境対応範囲)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-477A62?style=flat-square)](LICENSE)

**UnityExplorerの導入・復元・ログ診断をまとめた、Windows向けインストーラー。**

Unityゲームの構成を解析し、BepInExまたはMelonLoaderとUnityExplorerの導入を支援します。

Unity開発者・MOD開発者が、調査・改変の権限を持つ環境でデバッグや動作調査を行うためのツールです。

[**最新版をダウンロード**](https://github.com/Altiveil/UnityExplorer-Installer/releases/latest) · [使い方](#使い方) · [対応範囲](#動作環境対応範囲) · [変更履歴](CHANGELOG.md) · [不具合報告](https://github.com/Altiveil/UnityExplorer-Installer/issues)

> **このリポジトリは、Altiveilが制作するインストーラーです。**
>
> UnityExplorerの原作は **[sinai-dev / UnityExplorer](https://github.com/sinai-dev/UnityExplorer)** です。
>
> Unity、UnityExplorer、BepInEx、MelonLoaderの公式ツールではありません。

## このツールでできること

| やりたいこと | Installerの役割 |
| :--- | :--- |
| ゲームに合う導入構成を選ぶ | Unityバージョン、Mono / IL2CPP、CPUアーキテクチャ、既存ローダーを解析 |
| 変更内容を先に確認する | 追加・置換・変更なしをファイル単位でプレビュー |
| 導入を取り消す | 保存した履歴とバックアップから直近の導入を復元 |
| 起動時の問題を調べる | ローダーやUnityのログから初期化状況とエラーを診断 |

**ゲーム内でオブジェクトを探索するのはUnityExplorer、導入・復元を支援するのがこのInstallerです。**

### 目次

- [ダウンロード](#ダウンロード)
- [スクリーンショット](#スクリーンショット)
- [使い方](#使い方)
- [主な機能](#主な機能)
- [動作環境・対応範囲](#動作環境対応範囲)
- [復元・トラブル時](#復元トラブル時)
- [よくある質問](#よくある質問)
- [CLI](#cli)
- [開発・ビルド](#開発ビルド)
- [利用目的と免責事項](#利用目的と免責事項)
- [ライセンス・クレジット](#ライセンスクレジット)

## ダウンロード

**[最新版のReleaseを開く](https://github.com/Altiveil/UnityExplorer-Installer/releases/latest)** → **Assets** → **`Altiveil-UnityExplorer.exe`**

通常の利用にはGUI版だけで十分です。Pythonの追加インストールは不要です。

| ファイル | 内容 | 選び方 |
| :--- | :--- | :--- |
| **`Altiveil-UnityExplorer.exe`** | GUI版 | **通常はこちら** |
| `ueinstall.exe` | CLI版 | コマンド操作・自動化向け |
| `Altiveil-UnityExplorer-<version>-source.zip` | ソースコード | 開発・ビルド向け |
| `SHA256SUMS.txt` | SHA-256一覧 | ダウンロードしたファイルの照合用 |
| `release-manifest.json` | バージョン・配布ファイル情報 | 配布内容の確認用 |

GUIの実行には **Microsoft Edge WebView2 Runtime** が必要です。配布EXEは現在、未署名です。

<details>
<summary><strong>ダウンロードしたファイルをSHA-256で照合する</strong></summary>

EXEと同じReleaseの `SHA256SUMS.txt` をダウンロードし、EXEを保存したフォルダーで実行します。

```powershell
Get-FileHash -LiteralPath '.\Altiveil-UnityExplorer.exe' -Algorithm SHA256
```

表示されたハッシュを `SHA256SUMS.txt` の同じファイル名の行と比較してください。英字の大文字・小文字は区別しません。

一致しない場合は実行せず、同じReleaseからダウンロードし直してください。ハッシュの一致は公開されたファイルとの一致を確認するもので、コード署名の代わりではありません。

</details>

## スクリーンショット

### UnityExplorerの画面

Scene Explorer、Inspector、C# Consoleなどを使って、実行中のシーンやオブジェクトを調べられます。

[![UnityExplorer：Scene Explorer、Inspector、C# Console、Object Search](https://raw.githubusercontent.com/sinai-dev/UnityExplorer/master/img/preview.png)](https://github.com/sinai-dev/UnityExplorer/blob/master/img/preview.png)

> **画像出典： [sinai-dev / UnityExplorer — img/preview.png](https://github.com/sinai-dev/UnityExplorer/blob/master/img/preview.png)**
>
> 原作リポジトリが公開している紹介画像です。画像をクリックすると元画像のページを開けます。
>
> **UnityExplorer自体の画面です。** Altiveil Installerの画面ではありません。<br>
> 表示はバージョンや構成によって異なります。

### Altiveil Installerの画面

**ゲーム選択 → 導入内容の確認 → インストール** の3ステップで操作します。

<details>
<summary><strong>Installerのスクリーンショットを開く</strong></summary>

<p align="center">
  <img src="docs/screenshots/wails-0.4.3.png" alt="Altiveil UnityExplorer Installer v0.4.3：ゲーム選択、導入内容確認、インストール、ログ欄" width="420">
</p>

**画像：Altiveil Installer v0.4.3の初期画面。** 配布用EXEを起動して撮影しています。

</details>

## 使い方

導入前にゲームを終了し、ゲーム・設定・セーブデータのバックアップを用意してください。

1. **`Altiveil-UnityExplorer.exe` を起動する**
2. **STEP 01 — ゲームを選択**<br>
   ゲームのEXEまたはフォルダーを指定します。ドラッグ＆ドロップにも対応しています。
3. **STEP 02 — 導入内容を確認**<br>
   「導入内容を取得」を押し、「変更一覧」で追加・置換するファイルを確認します。
4. **STEP 03 — インストール**<br>
   内容を確認して実行します。既存ファイルを置き換える場合は、追加の確認が必要です。
5. **ゲームを起動する**<br>
   UnityExplorerの標準開閉キーは **F7** です。起動後は「ログ診断」から初期化状況を確認できます。

> **`Altiveil-Launch.exe` から起動する案内が出た場合は、そのランチャーを使ってください。**<br>
> インストーラーが対象ゲームのフォルダー内に作成します。

導入内容のプレビューはゲームフォルダーを書き換えません。

ファイル配置の完了と、ゲーム内でUnityExplorerが正常に動くことは別です。

## 主な機能

- **ゲーム構成の解析** — Mono / IL2CPP、x86 / x64、Unityバージョン、既存ローダーを判別
- **導入内容のプレビュー** — ファイルごとの追加・置換・変更なしを表示
- **ローダーと配布元の選択** — BepInEx / MelonLoaderと、カタログに登録されたUnityExplorerを使用
- **バックアップと復元** — 置換前ファイルを属性含め保存し、履歴整合性の非破壊確認や直近の導入の取り消しを実行
- **ログ診断** — BepInEx、MelonLoader、プリローダー、標準配置のPlayer.log、および専用ランチャーログ（`.ue-installer/launch.log`）を確認（構造化モーダル・JSON保存対応）
- **互換処理** — 対象条件に応じたScene API修正や起動パス対策（`Altiveil-Launch.exe` はコマンドライン引数をゲームへ転送）
- **CLI** — 解析・計画・導入・診断・履歴確認・復元をコマンドから実行

## 動作環境・対応範囲

| 項目 | 条件 |
| --- | --- |
| インストーラー | Windows 10 / 11、x64 |
| GUI | Microsoft Edge WebView2 Runtime |
| 対象 | Windows向けUnityゲーム、Mono / IL2CPP、x86 / x64 |
| ネットワーク | 配布物の自動取得時に必要 |
| 互換処理 | 構成によって.NET Framework 4のC#コンパイラーなどが必要 |

WebView2がない場合は、[Microsoft公式の配布ページ](https://developer.microsoft.com/microsoft-edge/webview2/)から入手してください。

ローダー自身の実行要件も満たす必要があります。配布EXEは現在、未署名です。

| ローダー | 導入経路 |
| --- | --- |
| BepInEx 5 / Mono | 新規導入・既存環境への追加。通常のMonoでの既定 |
| 現行BepInEx 6 / Mono・IL2CPP | BEビルドの新規導入・既存環境への追加 |
| 旧BepInEx 6 | 対応する既存環境への追加 |
| MelonLoader 0.6以降 / IL2CPP | 新規導入・既存環境への追加 |
| MelonLoader 0.5 / Mono・IL2CPP | 構成を明示して導入 |
| MelonLoader 0.7.3 / Mono | Unity 6000.6 x64向けの専用構成 |

**すべてのUnityバージョン・ゲーム・MODの組み合わせに対応するものではありません。**

- 配布元によって選択できる構成とUnityの範囲が異なります
- 既存ローダーは優先し、別ローダーへ自動移行しません
- 混在したローダーや未知のプロキシDLLは推測で置換しません

Unity Editor、Linux / macOS、Windows ARM64、Standalone注入、暗号化や特殊なファイル配置は自動導入の対象外です。

### Unityごとの互換処理

- **Unity 2019.2 / Mono / x64 / BepInEx 5**<br>
  日本語などの非ASCIIフォルダーでは、起動パス対策用の `Altiveil-Launch.exe` を追加します。
- **Unity 6000.3 / Mono / BepInEx 5**<br>
  対象の旧Scene API参照に対して互換処理を行います。
- **Unity 6000.6 / Mono / x64**<br>
  新規導入ではMelonLoader 0.7.3と専用のUnityExplorer構成を選択します。
  導入後は `Altiveil-Launch.exe` を使います。6000.7以降・IL2CPP・x86はこの専用構成の対象外です。

起動パス対策にはASCIIのゲームEXE名と空きドライブ文字が必要です。

ランチャーの強制終了などで、一時ドライブの割り当てがログオフまで残る場合があります。

互換処理はゲーム本体のDLLを直接書き換えません。

配布元ごとの詳細は [配布元と対応範囲](docs/FORKS.md) を参照してください。

## 復元・トラブル時

## 復元・トラブル時

**LOG欄のメニュー**から、ログの保存、導入履歴と整合性の確認（`履歴を確認`）、直近の導入の取り消しを行えます。

- 履歴とバックアップはゲーム内の `.ue-installer/` に保存されます。復元するまで保持してください。
- 復元は新しい履歴から順に行います。導入後に編集されたファイルや不正な履歴がある場合は停止します。
- 途中停止した導入や外部編集が疑われる場合は、先に「履歴を確認」または CLI の `history` で状態を確認してください。
- ゲームが後から生成した設定・ログ・セーブデータまで元に戻す機能ではありません。
- 未完了の導入がある場合は、取り消しを実行してから再度導入してください。

起動に失敗した場合は「ログ診断」を実行してください。<br>
追記型の複数起動ログでは最新セッションを切り出して確認し、ログの初期化表示だけで全機能の正常動作は判断できません。

大きなログの中間部分や独自のログ出力先は、診断で読み取られない場合があります。

不具合を報告する際は、インストーラーのバージョン、Unityバージョン、Mono / IL2CPP、選択した構成、再現手順、関連ログを添えてください。

公開前にログ中のユーザー名・個人パスなどを確認してください。

## よくある質問

<details>
<summary><strong>ゲーム本体が32bitでも使えますか？</strong></summary>

Installer自身にはWindows x64が必要ですが、導入対象にはx86のUnityゲームも含まれます。選択できるローダー・配布元・互換処理は構成によって異なります。

</details>

<details>
<summary><strong>すでにBepInExやMelonLoaderが入っている場合は？</strong></summary>

既存ローダーを優先して構成を選びます。別ローダーへの自動移行は行いません。混在した環境や未知のプロキシDLLを検出した場合は、推測で置き換えず停止します。

</details>

<details>
<summary><strong>「配置完了」なのにUnityExplorerが表示されません。</strong></summary>

配置完了は、ファイルの導入処理が完了したことを示します。ゲーム内の互換性やUI表示の成功を意味しません。

ゲームを起動して **F7** を試し、Installerの「ログ診断」で起動ログを確認してください。専用ランチャーを案内された構成では `Altiveil-Launch.exe` から起動します。

</details>

<details>
<summary><strong>導入前の状態に完全に戻せますか？</strong></summary>

復元の対象はInstallerが記録したファイル変更です。ゲームが後から作成した設定、ログ、セーブデータは対象外です。

`.ue-installer/` の履歴とバックアップが必要です。導入後にファイルを変更した場合などは、上書きによるデータ消失を避けるため復元を停止します。

</details>

## CLI

`ueinstall.exe` を使うと、同じ導入エンジンをコマンドから操作できます。

```powershell
.\ueinstall.exe inspect 'C:\Games\Example\Game.exe'
.\ueinstall.exe plan 'C:\Games\Example'
.\ueinstall.exe install 'C:\Games\Example'
.\ueinstall.exe diagnose 'C:\Games\Example'
.\ueinstall.exe history 'C:\Games\Example'
.\ueinstall.exe rollback 'C:\Games\Example'
```

### コマンド一覧

| コマンド | 処理 |
| :--- | :--- |
| `inspect <path>` | ゲームの構成を解析 |
| `plan <path>` | 必要な配布物を準備し、変更予定を表示。ゲームフォルダーは変更しません |
| `install <path>` | 計画を作成し、ファイルを導入 |
| `diagnose <path>` | ログを診断 |
| `rollback <path>` | 直近の導入を取り消し |
| `licenses` | 同梱ライセンス全文をJSONで表示 |
| `--version` | Installerのバージョンを表示 |

`<path>` にはゲームEXEまたはゲームフォルダーを指定します。

### 構成を指定するオプション

`plan` と `install` では、次のオプションを使用できます。

| オプション | 用途 |
| :--- | :--- |
| `--profile` | 導入プロファイルを指定。既定は `auto` |
| `--explorer-source` | カタログに登録されたUnityExplorerの配布元IDを指定 |
| `--loader-tag` / `--explorer-tag` | 取得する配布物のタグなどを指定 |
| `--loader-zip` / `--explorer-zip` | 手元の配布ZIPを指定 |
| `--catalog` | 使用するカタログJSONを指定 |
| `--no-compat` | 互換修正を無効化。Unity 6.6専用構成では使用不可 |

配布元やプロファイルの選択条件は [配布元と対応範囲](docs/FORKS.md) と [catalog.json](catalog.json) を参照してください。ZIPやタグを指定しても、互換性・配布物の検査を省略することはできません。

既存ファイルの置換を許可する場合は `install` に `--replace` を付けます。

使用できるオプションは `--help` または `install --help` で確認できます。

標準出力はJSON、進行・エラーは標準エラーへ出力します。

`plan` と `install` はそれぞれ新しく計画を作成します。GUIでは、確認したプレビューを一度だけ実行します。

CLIの終了コードは、正常終了が `0`、処理中のエラーが `1`、引数エラーやGUI起動案内が `2` です。`--help` と `--version` はJSONではなくテキストを表示します。

## 開発・ビルド

GUIはWails / Go、導入エンジンはPython、画面はHTML / CSS / JavaScriptで構成されています。

必要なツール: **Python 3.12 x64、Go 1.26.2以降、Node.js 24以降、PowerShell**。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build.ps1 -Python '.\.venv\Scripts\python.exe'
```

ビルド結果は `dist/` に出力されます。初回ビルドにはネットワーク接続が必要です。

### ソース構成

| パス | 役割 |
| :--- | :--- |
| `desktop/` | Wailsアプリ、Go側の処理、導入エンジンとの通信 |
| `desktop/frontend/` | HTML / CSS / JavaScriptによる画面と状態管理 |
| `ueinstaller/` | ゲーム解析、配布物の準備、導入、復元、ログ診断、CLI |
| `assets/` | 互換処理と専用ランチャーのC#ソース |
| `catalog.json` | ローダー・UnityExplorerの導入構成 |
| `tests/` | 導入エンジンや互換処理のテスト |
| `tools/` | 配布物の確認・ライセンス収集・パッケージ作成 |

`build.ps1` は書式・静的解析・テスト・EXE生成・パッケージ作成を順に実行します。冒頭のBuildバッジは `main` のGitHub Actionsの状態を示し、個々のゲームでの動作保証を示すものではありません。

### 関連ドキュメント

- [設計と保証範囲](docs/ENGINEERING.md)
- [コントリビューション](CONTRIBUTING.md)
- [リリース手順](docs/RELEASING.md)
- [変更履歴](CHANGELOG.md)

## 利用目的と免責事項

自分が開発するソフトウェア、または調査・改変の権限を持つ環境で利用してください。

本ツールは、対象ソフトウェアや第三者のコード・アセットを解析・改変・再配布する権利を付与しません。

適用される法令、ライセンス、利用規約、必要な許諾は利用者が確認してください。

オンライン対戦での不正行為、アンチチート・DRM・アクセス制限の回避、権限のない改変を支援することは目的としていません。

この説明はApache-2.0に追加の用途制限を設けるものではありません。

本ツールは**現状のまま（AS IS）・無保証**で提供します。

互換性、特定目的への適合性、エラーの不存在を保証しません。

ゲーム・設定・セーブデータの破損や消失などに備え、独立したバックアップを用意してください。

適用法令が許容する範囲で、Altiveilおよび貢献者は利用または利用不能に起因する損害について責任を負いません。

法令上排除できない責任を免除するものではありません。正式な条件は [LICENSE](LICENSE) の第7条・第8条に従います。

## ライセンス・クレジット

インストーラーの独自コードは **[Apache License 2.0](LICENSE)** です。

第三者のソフトウェアには、それぞれのライセンスが適用されます。

[NOTICE](NOTICE)、[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)、[依存ライセンス](licenses-wails/)を保持してください。

| プロジェクト | 作者・開発元 |
| --- | --- |
| このインストーラー | **Altiveil** |
| UnityExplorer原作 | [sinai-dev](https://github.com/sinai-dev/UnityExplorer) |
| 標準UnityExplorerフォーク | [yukieiji](https://github.com/yukieiji/UnityExplorer) |
| Unity 6.6向け採用フォーク | [Jettcodey](https://github.com/Jettcodey/UnityExplorer) |
| BepInEx | [BepInEx contributors](https://github.com/BepInEx/BepInEx) |
| MelonLoader | [LavaGang & contributors](https://github.com/LavaGang/MelonLoader) |
| Wails | [Wails contributors](https://github.com/wailsapp/wails) |

Altiveilの名前・商標を使って、改変版や再配布物が公式・公認であると誤認させる権利を付与するものではありません。
