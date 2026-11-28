# Altiveil · UnityExplorer Installer

**UnityExplorerの導入・復元・ログ診断を、ひとつのWindowsアプリで実行できます**

Unityゲームの構成を解析し、BepInExまたはMelonLoaderとUnityExplorerの導入を支援します。  
Unity開発者・MOD開発者が、調査・改変の権限を持つ環境でデバッグや動作調査を行うためのツールです。

**Windows x64 · GUI / CLI · Apache-2.0**

> UnityExplorer原作は [sinai-dev](https://github.com/sinai-dev/UnityExplorer) によるものです。<br>
> Altiveilはインストーラーを制作しています。<br>
> Unity、UnityExplorer、BepInEx、MelonLoaderの公式ツールではありません

## スクリーンショット

### UnityExplorer — 導入するツール

[![UnityExplorerのScene Explorer、Inspector、C# Console、Object Search](https://raw.githubusercontent.com/sinai-dev/UnityExplorer/master/img/preview.png)](https://github.com/sinai-dev/UnityExplorer/blob/master/img/preview.png)
実行中のシーンやオブジェクトを探索し、プロパティの確認やC#コードの実行を行えます。

画像出典：[sinai-dev / UnityExplorer](https://github.com/sinai-dev/UnityExplorer)<br>
本家が公開している紹介画像です。<br>
画面は使用するバージョンや構成によって異なります。

### Altiveil Installer — 導入を支援するアプリ

<img src="docs/screenshots/wails.png" alt="Altiveil UnityExplorer Installerのゲーム選択・導入内容確認・インストール画面" width="420">
※画像はv0.3.0の物になります

ゲーム選択、導入内容の確認、インストールを3つのステップで進めます。<br>
画像はGUIの表示例です。

## ダウンロード

このリポジトリの **Releases** を開き、リリースの **Assets** からダウンロードしてください。

| ファイル | 用途 |
| --- | --- |
| **`Altiveil-UnityExplorer.exe`** | **通常はこちら。GUI版** |
| `ueinstall.exe` | コマンド操作・自動化用のCLI版 |
| `Altiveil-UnityExplorer-<version>-source.zip` | 対応するバージョンのソースコード |
| `SHA256SUMS.txt` | 配布ファイルのSHA-256一覧 |
| `release-manifest.json` | バージョン・配布ファイル情報 |

GUI版だけを使う場合、CLI版やソースZIPのダウンロードは不要です。
Pythonの追加インストールも不要です。

## 使い方

導入前にゲームを終了し、ゲーム・設定・セーブデータのバックアップを用意してください。

1. **`Altiveil-UnityExplorer.exe` を起動する**
2. **STEP 01 — ゲームを選択**  
   ゲームのEXEまたはフォルダーを指定します。ドラッグ＆ドロップにも対応しています。
3. **STEP 02 — 導入内容を確認**  
   「導入内容を取得」を押し、「変更一覧」で追加・置換するファイルを確認します。
4. **STEP 03 — インストール**  
   内容を確認して実行します。既存ファイルを置き換える場合は、追加の確認が必要です。
5. **ゲームを起動する**  
   UnityExplorerの標準開閉キーは **F7** です。起動後は「ログ診断」から初期化状況を確認できます。

> **`Altiveil-Launch.exe` から起動する案内が出た場合は、そのランチャーを使ってください。**  
> インストーラーが対象ゲームのフォルダー内に作成します。

導入内容のプレビューはゲームフォルダーを書き換えません。  
ファイル配置の完了と、ゲーム内でUnityExplorerが正常に動くことは別です。

## 主な機能

- **ゲーム構成の解析** — Mono / IL2CPP、x86 / x64、Unityバージョン、既存ローダーを判別
- **導入内容のプレビュー** — ファイルごとの追加・置換・変更なしを表示
- **ローダーと配布元の選択** — BepInEx / MelonLoaderと、カタログに登録されたUnityExplorerを使用
- **バックアップと復元** — 置換前ファイルを保存し、直近の導入を取り消し
- **ログ診断** — BepInEx、MelonLoader、プリローダー、標準配置のPlayer.logを確認
- **互換処理** — 対象条件に応じたScene API修正や起動パス対策
- **CLI** — 解析・計画・導入・診断・復元をコマンドから実行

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

- **Unity 2019.2 / Mono / x64 / BepInEx 5**  
  日本語などの非ASCIIフォルダーでは、起動パス対策用の `Altiveil-Launch.exe` を追加します。
- **Unity 6000.3 / Mono / BepInEx 5**  
  対象の旧Scene API参照に対して互換処理を行います。
- **Unity 6000.6 / Mono / x64**  
  新規導入ではMelonLoader 0.7.3と専用のUnityExplorer構成を選択します。
  導入後は `Altiveil-Launch.exe` を使います。6000.7以降・IL2CPP・x86はこの専用構成の対象外です。

起動パス対策にはASCIIのゲームEXE名と空きドライブ文字が必要です。
ランチャーの強制終了などで、一時ドライブの割り当てがログオフまで残る場合があります。
互換処理はゲーム本体のDLLを直接書き換えません。

配布元ごとの詳細は [配布元と対応範囲](docs/FORKS.md) を参照してください。

## 復元・トラブル時

**LOG欄のメニュー**から、ログの保存と直近の導入の取り消しを行えます。

- 履歴とバックアップはゲーム内の `.ue-installer/` に保存されます。復元するまで保持してください。
- 復元は新しい履歴から順に行います。導入後に編集されたファイルや不正な履歴がある場合は停止します。
- ゲームが後から生成した設定・ログ・セーブデータまで元に戻す機能ではありません。
- 未完了の導入がある場合は、取り消しを実行してから再度導入してください。

起動に失敗した場合は「ログ診断」を実行してください。ログの初期化表示だけで全機能の正常動作は判断できません。
大きなログの中間部分や独自のログ出力先は、診断で読み取られない場合があります。

不具合を報告する際は、インストーラーのバージョン、Unityバージョン、Mono / IL2CPP、選択した構成、再現手順、関連ログを添えてください。
公開前にログ中のユーザー名・個人パスなどを確認してください。

## CLI

`ueinstall.exe` を使うと、同じ導入エンジンをコマンドから操作できます。

```powershell
.\ueinstall.exe inspect 'C:\Games\Example\Game.exe'
.\ueinstall.exe plan 'C:\Games\Example'
.\ueinstall.exe install 'C:\Games\Example'
.\ueinstall.exe diagnose 'C:\Games\Example'
.\ueinstall.exe rollback 'C:\Games\Example'
```

既存ファイルの置換を許可する場合は `install` に `--replace` を付けます。  
使用できるオプションは `--help` または `install --help` で確認できます。

標準出力はJSON、進行・エラーは標準エラーへ出力します。  
`plan` と `install` はそれぞれ新しく計画を作成します。GUIでは、確認したプレビューを一度だけ実行します。

## 開発・ビルド

GUIはWails / Go、導入エンジンはPython、画面はHTML / CSS / JavaScriptで構成されています。

必要なツール: **Python 3.12 x64、Go 1.26.2以降、Node.js 24以降、PowerShell**。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build.ps1 -Python '.\.venv\Scripts\python.exe'
```

ビルド結果は `dist/` に出力されます。初回ビルドにはネットワーク接続が必要です。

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
