/** Pure state transitions. Preview capability is invalidated on every input edit. */
export const initial = () => ({
  phase: "idle",
  path: "",
  game: null,
  preview: null,
  error: "",
  launcher: null,
  options: { profile: "auto", compat: true },
});
export function transition(state, event) {
  if (event.type === "edit")
    return {
      ...initial(),
      path: event.path,
      options: event.options ?? state.options,
    };
  if (event.type === "begin") {
    if (state.phase === "busy") throw new Error("Operation already active");
    return {
      ...state,
      phase: "busy",
      returnPhase: ["diagnose", "select"].includes(event.operation)
        ? state.phase
        : null,
      error: "",
      game: event.operation === "inspect" ? null : state.game,
      preview:
        event.operation === "prepare" || event.operation === "inspect"
          ? null
          : state.preview,
    };
  }
  if (event.type === "inspected")
    return { ...state, phase: "ready", game: event.game, preview: null };
  if (event.type === "prepared")
    return { ...state, phase: "preview", preview: event.preview };
  if (event.type === "installed")
    return {
      ...state,
      phase: "complete",
      preview: null,
      launcher: event.launcher ?? null,
    };
  if (event.type === "failed")
    return {
      ...state,
      phase: state.returnPhase ?? (state.game ? "ready" : "idle"),
      preview: state.returnPhase ? state.preview : null,
      returnPhase: null,
      error: event.message,
    };
  if (event.type === "settled")
    return {
      ...state,
      phase:
        state.returnPhase ??
        (state.preview ? "preview" : state.game ? "ready" : "idle"),
      returnPhase: null,
    };
  throw new Error("Unknown transition");
}
export const canInstall = (state) =>
  state.phase === "preview" && !!state.preview?.token;
export const counts = (preview) =>
  ["add", "replace", "unchanged"].map(
    (action) =>
      preview?.plan.files.filter((file) => file.action === action).length ?? 0,
  );
