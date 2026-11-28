import { Call, Events } from "/wails/runtime.js";
import { initial, transition, canInstall, counts } from "./state.mjs";

const $ = (id) => document.getElementById(id);
const call = (name, ...args) => Call.ByName(`main.Service.${name}`, ...args);
let state = initial();
let profiles = {};
let explorerSources = {};
let online = false;
let version = "";
const entries = [];
const dialog = $("dialog");

// A single stroke grid keeps action icons consistent at small window sizes.
const iconPaths = {
  info: "M12 17v-5m0-4h.01M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Z",
  folder: "M3 7V5a2 2 0 0 1 2-2h4l3 3h7a2 2 0 0 1 2 2v2M3 7h5l3 3h10l-3 10H3Z",
  search: "M21 21l-5-5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z",
  settings: "M4 7h7m6 0h3M4 17h1m6 0h9M11 4v6m6-6v6M5 14v6m6-6v6",
  install: "M12 3v12m-4-4 4 4 4-4M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5",
  more: "M5 12h.01M12 12h.01M19 12h.01",
  diagnose:
    "M14 2H5a1 1 0 0 0-1 1v18a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V8Zm0 0v6h6M7 15h3l2-4 2 7 2-3h1",
};
for (const slot of document.querySelectorAll("[data-icon]")) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", iconPaths[slot.dataset.icon]);
  svg.append(path);
  slot.replaceWith(svg);
}

function log(message) {
  const time = new Date().toLocaleTimeString("ja-JP", { hour12: false });
  const text = String(message);
  entries.push(`${time} ${text}`);
  if (entries.length > 1000) entries.shift();
  const row = document.createElement("p"),
    stamp = document.createElement("time");
  stamp.textContent = time;
  row.append(stamp, document.createTextNode(text));
  $("log").append(row);
  while ($("log").childElementCount > 1000) $("log").firstChild.remove();
  $("log").scrollTop = $("log").scrollHeight;
}
function render() {
  const busy = state.phase === "busy";
  document.body.classList.toggle("busy", busy);
  $("path").disabled = busy || !online;
  for (const id of ["browse", "settings", "tools", "about"])
    $(id).disabled = busy || !online;
  $("inspect").disabled = busy || !online || !state.path.trim();
  $("prepare").disabled = busy || !state.game;
  $("changes").disabled = busy || !state.preview;
  $("install").disabled = !canInstall(state);
  $("diagnose").disabled = busy || !state.path.trim() || !online;
  $("game-info").textContent = state.game
    ? `Unity ${state.game.unity} · ${state.game.backend.toUpperCase()} · ${state.game.arch}`
    : "ここにドロップしても選択できます";
  const [add, replace, unchanged] = counts(state.preview);
  $("summary").textContent = state.preview
    ? `${state.preview.plan.profile} · 追加 ${add} / 置換 ${replace} / 変更なし ${unchanged}`
    : "ゲームに合う構成を選び、変更予定を確認します。";
  $("install-info").textContent =
    state.phase === "complete"
      ? state.launcher
        ? "配置完了。ゲームフォルダーの Altiveil-Launch.exe から起動してください。"
        : "配置完了。ゲームを起動し、F7（標準）で確認できます。"
      : "内容を確認してから、セットアップを開始します。";
  $("step1").classList.toggle("done", !!state.game);
  $("step2").classList.toggle("active", !!state.game);
  $("step3").classList.toggle(
    "active",
    !!state.preview || state.phase === "complete",
  );
  $("status1").textContent = state.game ? "DETECTED" : "SELECT";
  $("status2").textContent = state.preview ? "REVIEWED" : "REVIEW";
  $("status3").textContent =
    state.phase === "complete" ? "COMPLETE" : "INSTALL";
  $("status").textContent = state.error
    ? `● ${state.error}`
    : busy
      ? "● 処理中 — 完了までお待ちください"
      : !online
        ? "● エンジンに接続中"
        : state.phase === "complete"
          ? "● 配置完了 · ゲーム内動作はログで確認"
          : state.preview
            ? "● 導入内容の確認ができました"
            : "● ゲームを選択して開始";
  $("status").classList.toggle("error", !!state.error);
}
function update(event) {
  state = transition(state, event);
  render();
}
async function execute(method, args = {}) {
  update({ type: "begin", operation: method });
  try {
    return await call("Execute", method, args);
  } catch (error) {
    const message = error.message ?? String(error);
    log(`エラー: ${message}`);
    update({ type: "failed", message });
    throw error;
  }
}
function handle(action) {
  return () =>
    Promise.resolve()
      .then(action)
      .catch((error) => {
        if (!state.error) {
          log(error.message ?? String(error));
          update({ type: "failed", message: error.message ?? String(error) });
        }
      });
}
async function inspect() {
  const game = await execute("inspect", { path: state.path });
  update({ type: "inspected", game });
  log(`ゲームを確認: ${game.exe}`);
}
function edit(path, options) {
  update({ type: "edit", path, options });
  $("path").value = path;
}

// Build dialogs only with text nodes: filenames, errors and catalog data are untrusted.
function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
}
function modal(title, build, actions = []) {
  $("dialog-title").textContent = title;
  $("dialog-body").replaceChildren();
  $("dialog-actions").replaceChildren();
  build($("dialog-body"));
  for (const action of actions) {
    const button = node(
      "button",
      action.label,
      action.primary ? "primary" : "",
    );
    button.type = "button";
    button.onclick = handle(async () => {
      await action.run();
    });
    $("dialog-actions").append(button);
  }
  dialog.showModal();
}
function changeList(container, preview) {
  container.append(node("p", preview.plan.game.root));
  for (const source of preview.plan.sources ?? []) {
    if (source.role === "explorer")
      container.append(
        node("p", `配布元: ${source.repository} / ${source.release}`),
        node("small", `ZIP SHA-256: ${source.sha256}`),
      );
  }
  for (const warning of preview.plan.warnings)
    container.append(node("p", warning, "error"));
  for (const file of preview.plan.files) {
    const row = node("div", undefined, "file-row");
    row.append(node("b", file.action), node("span", file.path));
    row.append(node("small", `SHA-256: ${file.after}`));
    container.append(row);
  }
}
function showChanges(installing = false) {
  if (!state.preview) return;
  const preview = state.preview;
  let checked;
  modal(
    installing ? "この内容でインストールしますか？" : "変更予定",
    (container) => {
      changeList(container, preview);
      if (counts(preview)[1]) {
        const label = node("label", undefined, "check");
        checked = document.createElement("input");
        checked.type = "checkbox";
        label.append(
          checked,
          document.createTextNode(
            "表示された既存ファイルのバックアップと置換を許可する",
          ),
        );
        container.append(label);
      }
      if (installing)
        container.append(node("p", "ゲームを終了してから実行してください。"));
    },
    installing
      ? [
          {
            label: "確認してインストール",
            primary: true,
            run: async () => {
              if (checked && !checked.checked) {
                checked.focus();
                return;
              }
              if (!canInstall(state) || state.preview !== preview)
                throw new Error("プレビューを再取得してください。");
              dialog.close();
              const result = await execute("install", {
                token: preview.token,
                confirmed: true,
                replace: !!checked?.checked,
              });
              update({ type: "installed", launcher: result.launcher });
              log(JSON.stringify(result, null, 2));
              log(
                "ファイル配置が完了しました。ゲーム内での動作はログ診断で確認してください。",
              );
            },
          },
        ]
      : [
          {
            label: "レポートを保存",
            run: async () => {
              await call("SaveReport", JSON.stringify(preview.plan, null, 2));
            },
          },
        ],
  );
}
function settings() {
  const fields = {};
  modal(
    "導入設定",
    (container) => {
      const label = node("label", "ローダー構成");
      const select = node("select");
      for (const key of ["auto", ...Object.keys(profiles)]) {
        const option = node(
          "option",
          key === "auto" ? "自動選択（推奨）" : key,
        );
        option.value = key;
        select.append(option);
      }
      select.value = state.options.profile;
      fields.profile = select;
      label.append(select);
      container.append(label);
      const sourceLabel = node("label", "UnityExplorer配布元（静的検証済み）");
      const sourceSelect = node("select");
      const defaultSource = node("option", "標準（yukieiji）/ 任意の手動ZIP");
      defaultSource.value = "default";
      sourceSelect.append(defaultSource);
      for (const [key, source] of Object.entries(explorerSources)) {
        const option = node("option", `${source.label} · ${source.tag}`);
        option.value = key;
        sourceSelect.append(option);
      }
      if (sourceSelect.options.length) {
        sourceSelect.value = state.options.explorer_source ?? "default";
        fields.explorer_source = sourceSelect;
        sourceLabel.append(sourceSelect);
        container.append(sourceLabel);
      }
      for (const [key, title, placeholder] of [
        ["loader_tag", "ローダーバージョン", "latest"],
        ["explorer_tag", "UnityExplorerバージョン", "latest = 検証済み固定版"],
        ["loader_zip", "手動ローダーZIP", "省略すると公式から取得"],
        ["explorer_zip", "手動UnityExplorer ZIP", "省略すると公式から取得"],
        ["catalog", "拡張カタログJSON", "標準カタログを使用"],
      ]) {
        const group = node("label", title),
          input = node("input");
        input.value = state.options[key] ?? "";
        input.placeholder = placeholder;
        fields[key] = input;
        group.append(input);
        container.append(group);
      }
      const labelCompat = node("label", undefined, "check"),
        compat = node("input");
      compat.type = "checkbox";
      compat.checked = state.options.compat;
      fields.compat = compat;
      labelCompat.append(
        compat,
        document.createTextNode(
          "対応するUnity互換修正・起動パス対策を有効にする",
        ),
      );
      container.append(labelCompat);
    },
    [
      {
        label: "設定を保存",
        primary: true,
        run: async () => {
          const options = {};
          for (const [key, field] of Object.entries(fields)) {
            if (key === "compat") options[key] = field.checked;
            else if (field.value.trim()) options[key] = field.value.trim();
          }
          dialog.close();
          edit(state.path, options);
          await execute("discard");
          update({ type: "settled" });
          if (state.path) await inspect();
        },
      },
    ],
  );
}
function tools() {
  modal(
    "ログと復元",
    (container) =>
      container.append(
        node(
          "p",
          "復元は直近の導入履歴に対して行います。導入後に編集されたファイルがある場合は停止します。",
        ),
      ),
    [
      {
        label: "ログ保存",
        run: async () => {
          await call("SaveReport", entries.join("\n"));
        },
      },
      {
        label: "直近の導入を取り消す",
        run: async () => {
          dialog.close();
          if (!state.path.trim())
            throw new Error("先にゲームを選択してください。");
          modal(
            "復元を実行しますか？",
            (container) => {
              container.append(
                node("p", state.path),
                node(
                  "p",
                  "ゲームを終了してください。直近の導入で追加・置換したファイルを復元します。",
                ),
              );
            },
            [
              {
                label: "確認して復元",
                run: async () => {
                  dialog.close();
                  const result = await execute("rollback", {
                    path: state.path,
                    confirmed: true,
                  });
                  edit(state.path);
                  log(JSON.stringify(result, null, 2));
                },
              },
            ],
          );
        },
      },
    ],
  );
}
$("path").addEventListener("input", () => edit($("path").value));
$("path").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !$("inspect").disabled) handle(inspect)();
});
$("inspect").onclick = handle(inspect);
$("browse").onclick = () =>
  modal(
    "ゲームを選択",
    (container) =>
      container.append(
        node("p", "Unityゲームの実行ファイル、またはフォルダーを選択します。"),
      ),
    ["exe", "folder"].map((kind) => ({
      label: kind === "exe" ? "EXEを選択" : "フォルダーを選択",
      run: async () => {
        dialog.close();
        update({ type: "begin", operation: "select" });
        let path;
        try {
          path = await call("Select", kind);
          update({ type: "settled" });
        } catch (error) {
          update({ type: "failed", message: error.message ?? String(error) });
          throw error;
        }
        if (path) {
          edit(path);
          await inspect();
        }
      },
    })),
  );
$("prepare").onclick = handle(async () => {
  const preview = await execute("prepare", {
    path: state.path,
    options: state.options,
  });
  update({ type: "prepared", preview });
  log("変更予定を取得しました。");
  for (const warning of preview.plan.warnings) log(warning);
});
$("changes").onclick = () => showChanges();
$("install").onclick = () => showChanges(true);
$("settings").onclick = settings;
$("tools").onclick = tools;
$("diagnose").onclick = handle(async () => {
  const result = await execute("diagnose", { path: state.path });
  update({ type: "settled" });
  log(JSON.stringify(result, null, 2));
});
$("about").onclick = () =>
  modal("Altiveil · UnityExplorer Installer", (container) => {
    container.append(
      node("p", `Version ${version} · Windows x64 · Wails 3`),
      node("p", "インストーラー制作・配布: Altiveil"),
      node("p", "UnityExplorer原作: sinai-dev"),
      node(
        "p",
        "採用フォーク: yukieiji / aldelaro5 / elidianesampaiotrabuco / Jettcodey",
      ),
      node(
        "p",
        "本インストーラーはUnityExplorerおよびローダー各プロジェクトの公式製品ではありません。",
      ),
      node("p", "画面: Wails / Go / WebView2。導入エンジン: Python（同梱）。"),
    );
    const button = node("button", "ライセンス・サードパーティー通知");
    button.type = "button";
    button.onclick = handle(async () => {
      const response = await fetch("notices.txt");
      if (!response.ok) throw new Error("ライセンスを読み込めません。");
      const text = await response.text();
      dialog.close();
      modal("ライセンス", (body) => body.append(node("pre", text)), [
        {
          label: "保存",
          run: async () => {
            await call("SaveReport", text);
          },
        },
      ]);
    });
    container.append(button);
  });
Events.On("engine-log", (event) => log(event.data));
Events.On("game-drop", (event) => {
  if (state.phase !== "busy" && !dialog.open)
    handle(async () => {
      edit(event.data);
      await inspect();
    })();
});
render();
try {
  const hello = await call("Execute", "hello", {});
  if (hello.protocol !== 1) throw new Error("エンジンの互換性がありません。");
  profiles = hello.profiles;
  explorerSources = hello.explorer_sources ?? {};
  version = hello.version;
  $("version-label").textContent = `v${version}`;
  online = true;
  log("準備完了。ゲームを選択してください。");
  render();
} catch (error) {
  update({ type: "failed", message: error.message ?? String(error) });
  log(state.error);
}
