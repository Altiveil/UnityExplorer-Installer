# UnityExplorerの配布元と対応範囲

配布元はGUIの設定、またはCLIの `--explorer-source` で選択できます。
対応するバージョン・配布物・SHA-256は [catalog.json](../catalog.json) で管理します。
カタログの対応範囲は、このインストーラーの導入対象を示すもので、上流プロジェクト全体の対応範囲や動作保証を意味しません。

## カタログに含まれる構成

| 配布元ID | 配布元・バージョン | 対象 |
| --- | --- | --- |
| `yukieiji` | [yukieiji/UnityExplorer](https://github.com/yukieiji/UnityExplorer) v4.13.6 | 通常の既定。Unity 6.6未満。ローダー別配布物を使用 |
| `sinai` | [sinai-dev/UnityExplorer](https://github.com/sinai-dev/UnityExplorer) 4.9.0 | BepInEx 5 Mono、Unity 6未満 |
| `aldelaro5` | [aldelaro5/UnityExplorer](https://github.com/aldelaro5/UnityExplorer) v5.0.2 | BepInEx 5 Mono、現行BepInEx 6 Mono / IL2CPP、Unity 6未満 |
| `plus` | [UnityExplorerPlus](https://github.com/elidianesampaiotrabuco/UnityExplorerPlus) v1.3-plus | BepInEx 5 Mono、現行BepInEx 6 Mono / IL2CPP、旧BepInEx 6 Mono。Unity 6.3未満 |
| `jettcodey` | [Jettcodey/UnityExplorer](https://github.com/Jettcodey/UnityExplorer) v4.15.0 | BepInEx 5 Mono、現行BepInEx 6 Mono / IL2CPP、旧BepInEx 6 Mono。Unity 6.6未満 |
| `jettcodey-unity66` | Jettcodey v4.15.0＋専用互換処理 | Unity 6000.6 Mono x64、MelonLoader 0.7.3 |

Unity 6000.6 Monoの現行MelonLoader構成では、既定の配布元は `jettcodey-unity66` になります。
詳細は [Unity 6.6 Monoの専用構成](UNITY66.md) を参照してください。

## 選択時の制約

- 既存ローダーの世代・種類を優先し、別ローダーへ自動移行しません。
- 標準カタログの `latest` は固定されたタグへ解決します。任意の最新版へ自動追従しません。
- SHA-256がカタログと一致しない配布物は拒否します。
- Unityバージョンが不明な場合、バージョン範囲が限定された配布元は選択できません。
- aldelaro5のMonoBleedingEdge専用版は、通常のMono版として扱いません。
- Plusなど別の配置を使う配布元でも、既存UnityExplorerとの重複導入を拒否します。
- Jettcodeyの通常構成には、旧Unity 6.3向けの独自Sceneパッチを重ねません。
- 独自カタログや手動ZIPにも、選択したローダーに対応する形式が必要です。

## カタログに含まれない配布元

GrahamKracker、limoka、およびURKit向けUnityRuntimeExplorerは、現在の標準カタログには含まれません。
圧縮形式、配置、追加依存、ローダーが異なる配布物を、名前だけで既存構成へ割り当てることはできません。

[UnityRuntimeExplorer](https://github.com/Jadis0x/UnityRuntimeExplorer) はURKit向けの別製品です。
BepInEx / MelonLoader向けの導入手順は流用できません。

## ライセンス

上流のソフトウェアにはそれぞれのライセンスが適用されます。
インストーラー独自コードのApache-2.0で置き換えるものではありません。
詳細は [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) を参照してください。
