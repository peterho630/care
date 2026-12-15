const $ = (id) => document.getElementById(id);

function show(message, ok = true) {
  $("status").textContent = message || (ok ? "完成" : "失敗");
  $("status").style.color = ok ? "#28734f" : "#a13431";
}

function describe(result) {
  if (!result) return "尚未同步。";
  if (result.created !== undefined && !result.message) return `${result.message || "同步完成"} 新增 ${result.created}、更新 ${result.updated}、失敗 ${result.errors}。`;
  return result.message || (result.ok ? "完成" : "尚未同步。");
}

chrome.runtime.sendMessage({type: "GET_STATUS"}, (config) => {
  $("icareUrl").value = config.icareUrl || "http://localhost:18000";
  $("autoSync").checked = config.autoSync !== false;
  $("intervalMinutes").value = config.intervalMinutes || 15;
  show(describe(config.lastResult), config.lastResult?.ok !== false);
});

$("syncNow").addEventListener("click", () => {
  show("正在讀取仁寶頁面…");
  chrome.runtime.sendMessage({type: "SYNC_NOW"}, (result) => show(describe(result), result?.ok !== false));
});

$("save").addEventListener("click", () => {
  chrome.runtime.sendMessage({type: "SAVE_SETTINGS", icareUrl: $("icareUrl").value, autoSync: $("autoSync").checked, intervalMinutes: $("intervalMinutes").value}, (result) => show(result?.ok ? "設定已儲存。" : "設定儲存失敗。", result?.ok));
});
